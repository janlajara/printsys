"""Declarative delimited extraction only; never executes uploaded/configured code."""
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from django.core.exceptions import ValidationError

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 50000
DELIMITERS = {'tab':'\t', 'comma':',', 'semicolon':';', 'pipe':'|'}
ENCODINGS = ('utf-8-sig', 'utf-16', 'cp1252')
QUOTE_CHARACTERS = {'double':'"', 'single':"'", 'none':None}
DEFAULT_SETTINGS = {
    'source':'main-device', 'delimiter':'tab', 'encoding':'utf-8-sig', 'quote_character':'double', 'header_rows':0,
    'identifier_column':1, 'timestamp_mode':'combined', 'timestamp_column':2,
    'date_column':None, 'time_column':None, 'timestamp_pattern':'%Y-%m-%d %H:%M:%S',
    'date_pattern':'%Y-%m-%d', 'time_pattern':'%H:%M:%S', 'timezone':'Asia/Manila',
    'direction_mode':'undirected', 'direction_column':None, 'in_values':'0,IN',
    'out_values':'1,OUT', 'event_id_column':None,
}
PRESETS = {
    'biometric': {**DEFAULT_SETTINGS, 'identifier_column':3, 'timestamp_column':5, 'header_rows':1, 'timestamp_pattern':'%Y/%m/%d  %H:%M'},
    'csv': {**DEFAULT_SETTINGS, 'delimiter':'comma', 'header_rows':1, 'timestamp_mode':'split',
            'timestamp_column':None, 'date_column':2, 'time_column':3},
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',',':'), default=str).encode()).hexdigest()


def validate_settings(config):
    import re
    if not isinstance(config,dict): raise ValidationError('Invalid parser configuration.')
    c = {key:config.get(key, default) for key,default in DEFAULT_SETTINGS.items()}
    if c['delimiter'] not in DELIMITERS or c['encoding'] not in ENCODINGS or c['quote_character'] not in QUOTE_CHARACTERS:
        raise ValidationError('Choose a supported delimiter and encoding.')
    if not isinstance(c['source'],str) or not re.fullmatch(r'[-a-zA-Z0-9_]{1,100}',c['source']):
        raise ValidationError('Enter a stable device/source key.')
    if type(c['header_rows']) is not int or not 0 <= c['header_rows'] <= 100:
        raise ValidationError('Header rows must be between 0 and 100.')
    if c['timestamp_mode'] not in ('combined','split') or c['direction_mode'] not in ('undirected','column'):
        raise ValidationError('Select timestamp and direction modes.')
    required = ['identifier_column'] + (['timestamp_column'] if c['timestamp_mode']=='combined' else ['date_column','time_column'])
    if c['direction_mode']=='column':
        required.append('direction_column')
        inv = {v.strip().casefold() for v in c['in_values'].split(',') if v.strip()}
        outv = {v.strip().casefold() for v in c['out_values'].split(',') if v.strip()}
        if not inv or not outv or inv & outv:
            raise ValidationError('IN and OUT values must be nonempty and distinct.')
    for key in ('identifier_column','timestamp_column','date_column','time_column','direction_column','event_id_column'):
        value = c[key]
        if (key in required and value is None) or (value is not None and (type(value) is not int or not 1 <= value <= 100)):
            raise ValidationError(f'{key.replace("_"," ").capitalize()} must be a column number from 1 to 100.')
    for key in ('timestamp_pattern','date_pattern','time_pattern'):
        value=c[key]
        if not isinstance(value,str) or len(value)>100 or not value:
            raise ValidationError('Provide valid date/time patterns of at most 100 characters.')
        directives=re.findall(r'%(.)',value)
        if any(x not in 'YymdHMSf% /' for x in directives) or '%z' in value:
            raise ValidationError('Use numeric date/time patterns: %Y, %y, %m, %d, %H, %M, %S, %f.')
        try:
            datetime.strptime(datetime(2025,9,16,7,1,2).strftime(value),value)
        except ValueError:
            raise ValidationError('Invalid date/time pattern.')
    pattern=c['timestamp_pattern'] if c['timestamp_mode']=='combined' else c['date_pattern']+' '+c['time_pattern']
    if not all(part in pattern for part in ('%m','%d','%H','%M')) or not ('%Y' in pattern or '%y' in pattern):
        raise ValidationError('Timestamp patterns must include year, month, day, hour and minute.')
    try:
        ZoneInfo(c['timezone'])
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise ValidationError('Select a valid timezone.')
    return c


def localize(naive, zone):
    """Reject nonexistent and ambiguous wall times instead of silently choosing a fold."""
    candidates = {naive.replace(tzinfo=zone,fold=fold).astimezone(timezone.utc)
                  for fold in (0,1)
                  if naive.replace(tzinfo=zone,fold=fold).astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)==naive}
    if len(candidates)!=1:
        raise ValueError('Ambiguous or nonexistent local time; review the source timezone.')
    return candidates.pop()


def parse_file(content, config):
    c=validate_settings(config)
    if not content or len(content)>MAX_BYTES:
        raise ValidationError('Upload a nonempty file no larger than 10 MB.')
    try:
        text=content.decode(c['encoding'])
    except (UnicodeDecodeError, UnicodeError):
        raise ValidationError('The file cannot be decoded using this format’s encoding.')
    if '\x00' in text:
        raise ValidationError('The file contains unexpected binary data.')
    physical=io.StringIO(text,newline='').readlines()
    quote=QUOTE_CHARACTERS[c['quote_character']]
    reader=csv.reader(io.StringIO(text,newline=''),delimiter=DELIMITERS[c['delimiter']],quotechar=quote,quoting=csv.QUOTE_MINIMAL if quote else csv.QUOTE_NONE,strict=True)
    rows=[]; previous=0
    zone=ZoneInfo(c['timezone'])
    try:
        for index,columns in enumerate(reader):
            if len(rows)>=MAX_ROWS:
                raise ValidationError('Files are limited to 50,000 rows. Split the export and retry.')
            number=previous+1
            raw=''.join(physical[previous:reader.line_num]); previous=reader.line_num
            row={'number':number,'raw':raw,'extracted':{},'timestamp':None,'status':'parsed','issues':[]}
            if index<c['header_rows'] or not columns or all(not v.strip() for v in columns):
                row['status']='header' if index<c['header_rows'] else 'blank'
                rows.append(row); continue
            def cell(key):
                return columns[c[key]-1].strip()
            try:
                identifier=cell('identifier_column')
                if not identifier or len(identifier)>100:
                    raise ValueError('Employee identifier is missing or too long.')
                row['extracted']={'source':c['source'],'identifier':identifier,'direction':None,'device_event_id':''}
                if c['timestamp_mode']=='combined':
                    original=cell('timestamp_column'); naive=datetime.strptime(original,c['timestamp_pattern'])
                else:
                    original=cell('date_column')+' '+cell('time_column')
                    naive=datetime.strptime(original,c['date_pattern']+' '+c['time_pattern'])
                row['extracted']['local_timestamp']=original
                row['timestamp']=localize(naive,zone)
                row['extracted']['timestamp']=row['timestamp'].isoformat()
                if c['direction_mode']=='column':
                    value=cell('direction_column').casefold()
                    if value in {v.strip().casefold() for v in c['in_values'].split(',')}: direction='in'
                    elif value in {v.strip().casefold() for v in c['out_values'].split(',')}: direction='out'
                    else: raise ValueError('Unknown event direction.')
                    row['extracted']['direction']=direction
                if c['event_id_column']:
                    event_id=cell('event_id_column')
                    if not event_id or len(event_id)>200:
                        raise ValueError('Device event ID is missing or too long.')
                    row['extracted']['device_event_id']=event_id
            except (IndexError,ValueError,OverflowError) as exc:
                row['status']='invalid'
                row['issues']=[str(exc) if not isinstance(exc,IndexError) else 'A configured column is missing.']
            rows.append(row)
    except csv.Error as exc:
        rows.append({'number':previous+1,'raw':''.join(physical[previous:]),'extracted':{},'timestamp':None,'status':'invalid','issues':['Invalid delimited row: '+str(exc)]})
    return rows


def dataset_fingerprint(rows, source):
    # An identical normalized complete export can differ in encoding/line endings.
    # Multiplicity and source order remain significant: repeated physical swipes survive.
    return digest([source,[(r['status'],{k:v for k,v in r['extracted'].items() if k!='local_timestamp'},
                           r['raw'] if r['status']=='invalid' else None)
                          for r in rows if r['status'] not in ('header','blank')]])
