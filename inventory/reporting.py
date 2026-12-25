"""Shared, unpaginated report data for the dashboard preview and PDF export."""

from collections import defaultdict
from datetime import datetime, time, timedelta
from math import cos, pi, sin

from django.db.models import BigIntegerField, Case, Count, DecimalField, F, Q, Sum, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from core.utils import p
from inventory.models import Item, StockMovement


COLORS = ('#7240a8', '#286cad', '#287765', '#925b17', '#a43c61', '#52606d')


def quantity_parts(value, item):
    """Represent a base-unit balance once, as full packs and a remainder."""
    negative, remaining = value < 0, abs(value)
    parts = []
    if item.pack_uom and item.pack_quantity > 1 and remaining:
        packs, remaining = divmod(remaining, item.pack_quantity)
        if packs:
            parts.append(f'{packs:,} {p.plural(item.pack_uom, packs)}')
    if remaining or not parts:
        parts.append(f'{remaining:,} {p.plural(item.individual_uom, remaining)}')
    if negative:
        # A leading minus must apply to the entire mixed-unit quantity.
        return ['-(' + ' + '.join(parts) + ')'] if len(parts) > 1 else ['-' + parts[0]]
    return parts


def build_report(filters, include_suppliers=True):
    generated = timezone.now()
    zone = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(filters['start_date'], time.min), zone)
    end = timezone.make_aware(datetime.combine(filters['end_date'] + timedelta(days=1), time.min), zone)
    period = Q(movements__timestamp__gte=start, movements__timestamp__lt=end,
               movements__timestamp__lte=generated)
    normalized = F('movements__quantity') * Case(
        When(movements__is_packed=True, then=F('movements__pack_quantity')),
        default=Value(1), output_field=BigIntegerField(),
    )
    signed = Case(When(movements__movement_type='DEPOSIT', then=normalized),
                  When(movements__movement_type='WITHDRAW', then=-normalized),
                  default=Value(0), output_field=BigIntegerField())

    def total(expression, condition):
        return Coalesce(Sum(expression, filter=condition & Q(movements__is_deleted=False), output_field=BigIntegerField()),
                        Value(0), output_field=BigIntegerField())

    items = Item.objects.select_related('category').annotate(
        opening=total(signed, Q(movements__timestamp__lt=start, movements__timestamp__lte=generated)),
        incoming=total(normalized, period & Q(movements__movement_type='DEPOSIT')),
        outgoing=total(normalized, period & Q(movements__movement_type='WITHDRAW')),
        available=total(signed, Q(movements__timestamp__lte=generated)),
        transactions=Count('movements', filter=period & Q(movements__is_deleted=False)),
    ).order_by(F('category__name').asc(nulls_last=True), 'name', 'pk')
    register, balances = [], []
    counts = defaultdict(int)
    for item in items.iterator(chunk_size=1000):
        category = item.category.name if item.category else 'Uncategorized'
        row = {'id': item.pk, 'name': Item.generate_name(item.name, item.attributes),
               'category': category, 'stock': quantity_parts(item.available, item),
               'zero': item.available == 0}
        register.append(row)
        if filters['category'] and item.category_id != filters['category'].pk:
            continue
        if not item.transactions:
            continue
        row = {**row, 'opening': quantity_parts(item.opening, item),
               'incoming': quantity_parts(item.incoming, item),
               'outgoing': quantity_parts(item.outgoing, item),
               'closing': quantity_parts(item.opening + item.incoming - item.outgoing, item),
               'transactions': item.transactions}
        balances.append(row)
        counts[category] += item.transactions

    def item_order(row):
        return row['category'].casefold(), row['name'].casefold(), row['id']

    register.sort(key=item_order)
    balances.sort(key=item_order)

    deposits = StockMovement.objects.filter(
        movement_type='DEPOSIT', timestamp__gte=start, timestamp__lt=end, timestamp__lte=generated,
        supplier__isnull=False,
    ).filter(Q(purpose__name__iexact='Purchase') | Q(purpose__name__iexact='Purchase Order'))
    if filters['category']:
        deposits = deposits.filter(item__category=filters['category'])
    # unit_price is per recorded unit: a packed deposit's price is per pack.
    suppliers = list(deposits.values('supplier_id', 'supplier__name').annotate(
        value=Sum(F('quantity') * F('unit_price'), output_field=DecimalField(max_digits=24, decimal_places=2)),
        unpriced=Count('pk', filter=Q(unit_price__isnull=True)),
    ).order_by(F('value').desc(nulls_last=True), 'supplier__name', 'supplier_id')) if include_suppliers else []
    missing_prices = sum(row['unpriced'] for row in suppliers)
    top_suppliers = [dict(row, value_display=f"{row['value']:,.2f}")
                     for row in suppliers if row['value'] is not None][:10]
    top_items = sorted((row for row in balances if row['transactions']),
                       key=lambda row: (-row['transactions'], row['name'], row['id']))[:10]
    report = {'start': filters['start_date'], 'end': filters['end_date'], 'generated': timezone.localtime(generated),
              'scope': str(filters['category'] or 'All categories'),
              'can_view_suppliers': include_suppliers, 'top_items': top_items, 'suppliers': top_suppliers, 'missing_prices': missing_prices,
              'categories': category_chart(counts), 'balances': balances, 'register': register}
    # Measure rows with the same font and widths used in the PDF. Long names
    # consume more space rather than being clipped or dropped from an export.
    from inventory.report_pdf import paginate_report
    report['pages'] = paginate_report(report)
    return report


def category_chart(counts):
    rows = sorted(((name, count) for name, count in counts.items() if count), key=lambda r: (-r[1], r[0]))
    if len(rows) > 6:
        rows = rows[:5] + [('Other categories', sum(count for _, count in rows[5:]))]
    total = sum(count for _, count in rows)
    if not total:
        return []
    # Preserve every category; assign deterministic colors even beyond the palette.
    result = []
    angle = -pi / 2
    for index, (name, count) in enumerate(rows):
        sweep = count / total * 2 * pi
        mid = angle + sweep / 2
        x, y = 90 + 52 * cos(mid), 90 + 52 * sin(mid)
        path = f'M90,90 L{90 + 84*cos(angle):.4f},{90 + 84*sin(angle):.4f} A84,84 0 {int(sweep > pi)},1 {90 + 84*cos(angle+sweep):.4f},{90 + 84*sin(angle+sweep):.4f} Z'
        result.append({'name': name, 'count': count, 'percent': f'{count/total*100:.1f}',
                       'color': COLORS[index % len(COLORS)], 'path': path,
                       'x': 90 if len(rows) == 1 else x, 'y': 90 if len(rows) == 1 else y,
                       'start': angle, 'sweep': sweep, 'single': len(rows) == 1})
        angle += sweep
    return result
