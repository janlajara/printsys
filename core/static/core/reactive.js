/* Shared behavior for pages that opt into reactive components. Libraries come from Unfold. */
(() => {
    const calendarDate = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

    document.addEventListener('alpine:init', () => {
        Alpine.data('reactiveRegion', () => ({
            pending: 0,
            error: '',
            get busy() { return this.pending > 0; },
            begin(event) {
                this.pending += 1;
                this.error = '';
                event.currentTarget.querySelector('[data-ui-form-errors]')?.replaceChildren();
            },
            finish(event) {
                this.pending = Math.max(0, this.pending - 1);
                const status = event.detail.xhr.status;
                if (status >= 400 && status !== 422) {
                    this.error = this.$el.dataset.errorMessage || 'The report could not be updated. Please try again.';
                }
            },
        }));

        Alpine.data('reportTabs', () => ({
            activeReport: 'history',
            summarySize: 6,
            historySize: 8,
            exportMode: false,
            requestedMode: 'dashboard',
            filtersDirty: false,
            appliedFilters: {},
            init() {
                this.exportMode = this.$el.dataset.mode === 'export';
                this.requestedMode = this.exportMode ? 'export' : 'dashboard';
                this.select(this.$el.dataset.report);
                this.summarySize = Number(this.$el.dataset.summarySize) || 6;
                this.historySize = Number(this.$el.dataset.historySize) || 8;
                this.appliedFilters = this.readFilters();
            },
            readFilters() {
                const form = this.$el.querySelector('#dashboard-filters');
                return Object.fromEntries(['start_date', 'end_date', 'category'].map(name => [name, form.elements[name].value]));
            },
            update(state) {
                this.exportMode = state.mode === 'export';
                this.requestedMode = this.exportMode ? 'export' : 'dashboard';
                this.appliedFilters = state.filters || this.appliedFilters;
                const current = this.readFilters();
                this.filtersDirty = Object.keys(this.appliedFilters).some(key => String(current[key]) !== String(this.appliedFilters[key]));
                this.select(state.report);
                this.summarySize = state.summary_size;
                this.historySize = state.history_size;
            },
            toggleExport(button) {
                this.requestedMode = this.exportMode ? 'dashboard' : 'export';
                this.$nextTick(() => button.form.requestSubmit());
            },
            select(report) {
                if (['history', 'summary'].includes(report)) this.activeReport = report;
            },
            navigate(event) {
                const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End'];
                if (!keys.includes(event.key)) return;
                const tabs = [...event.currentTarget.querySelectorAll('[role="tab"]')];
                const current = tabs.indexOf(document.activeElement);
                if (current < 0) return;
                event.preventDefault();
                const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1
                    : (current + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
                tabs[next].focus();
                if (tabs[next].getAttribute('aria-selected') !== 'true') tabs[next].click();
            },
        }));

        Alpine.data('dateRangeFilter', () => ({
            start: '',
            end: '',
            range: 'custom',
            init() {
                this.start = this.$refs.start.value;
                this.end = this.$refs.end.value;
                const today = new Date();
                const week = new Date(today);
                week.setDate(week.getDate() - 6);
                const month = new Date(today);
                month.setDate(1);
                const year = new Date(today);
                year.setMonth(0, 1);
                const thirty = new Date(today);
                thirty.setDate(thirty.getDate() - 29);
                if (this.end === calendarDate(today)) {
                    this.range = this.start === calendarDate(today) ? 'today'
                        : this.start === calendarDate(week) ? 'week'
                        : this.start === calendarDate(month) ? 'month'
                        : this.start === calendarDate(year) ? 'year'
                        : this.start === calendarDate(thirty) ? 'thirty' : 'custom';
                }
            },
            preset(period) {
                if (!['today', 'week', 'month', 'year', 'thirty'].includes(period)) return;
                const end = new Date();
                const start = new Date(end);
                if (period === 'week') start.setDate(start.getDate() - 6);
                if (period === 'thirty') start.setDate(start.getDate() - 29);
                if (period === 'month') start.setDate(1);
                if (period === 'year') start.setMonth(0, 1);
                // Format local calendar dates; UTC conversion can shift the selected day.
                this.start = calendarDate(start);
                this.end = calendarDate(end);
                this.$nextTick(() => this.$refs.dateRangeForm.requestSubmit());
            },
        }));

        Alpine.data('reportChart', () => {
            // Keep Chart.js instances outside Alpine's reactive proxy.
            let chart;
            let observer;
            return {
                init() {
                    this.$nextTick(() => {
                        if (!this.$el.isConnected) return;
                        const data = JSON.parse(this.$el.querySelector('script[type="application/json"]').textContent);
                        const styles = getComputedStyle(document.documentElement);
                        for (const dataset of data.datasets) {
                            const variable = dataset.backgroundColor.match(/^var\((.+)\)$/);
                            if (variable) dataset.backgroundColor = styles.getPropertyValue(variable[1]).trim();
                        }
                        chart = new Chart(this.$refs.canvas, {
                            type: 'bar',
                            data,
                            options: {
                                responsive: true,
                                maintainAspectRatio: false,
                                plugins: { legend: { position: 'bottom', labels: { font: { family: 'Inter' } } } },
                                scales: {
                                    x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } },
                                    y: { beginAtZero: true, ticks: { precision: 0 }, title: { display: true, text: 'Movements' } },
                                },
                            },
                        });
                        this.updateTheme();
                        observer = new MutationObserver(() => this.updateTheme());
                        observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
                    });
                },
                updateTheme() {
                    if (!chart) return;
                    const styles = getComputedStyle(document.documentElement);
                    const dark = document.documentElement.classList.contains('dark');
                    const text = styles.getPropertyValue(dark ? '--color-base-300' : '--color-base-600').trim();
                    const border = styles.getPropertyValue(dark ? '--color-base-700' : '--color-base-200').trim();
                    chart.options.plugins.legend.labels.color = text;
                    for (const axis of Object.values(chart.options.scales)) {
                        axis.ticks.color = text;
                        axis.grid.color = border;
                        if (axis.title) axis.title.color = text;
                    }
                    chart.update('none');
                },
                destroy() {
                    observer?.disconnect();
                    chart?.destroy();
                },
            };
        });
    });

    document.addEventListener('htmx:beforeSwap', event => {
        if (event.detail.xhr.status === 422 && event.detail.target.closest('.ui-reactive')) {
            // Render server-side form validation without replacing successful report data.
            event.detail.shouldSwap = true;
            event.detail.isError = false;
        }
    });

    const syncPaginationLinks = () => {
        // A sibling panel may have changed page since these links were rendered.
        document.querySelectorAll('[data-ui-pagination]').forEach(link => {
            const url = new URL(window.location.href);
            url.searchParams.delete('panel');
            url.searchParams.set(link.dataset.pageParameter, link.dataset.page);
            url.searchParams.set('report', link.dataset.panel);
            link.href = url.pathname + url.search;
            url.searchParams.set('panel', link.dataset.panel);
            const requestUrl = url.pathname + url.search;
            if (link.getAttribute('hx-get') !== requestUrl) {
                link.setAttribute('hx-get', requestUrl);
                htmx.process(link);
            }
        });
        document.querySelectorAll('[data-ui-report-tab]').forEach(link => {
            const url = new URL(window.location.href);
            url.searchParams.delete('panel');
            url.searchParams.set('report', link.dataset.uiReportTab);
            link.href = url.pathname + url.search;
            url.searchParams.set('panel', 'reports');
            const requestUrl = url.pathname + url.search;
            if (link.getAttribute('hx-get') !== requestUrl) {
                link.setAttribute('hx-get', requestUrl);
                htmx.process(link);
            }
        });
        document.querySelectorAll('[data-ui-page-size]').forEach(form => {
            const params = new URLSearchParams(window.location.search);
            params.delete('panel');
            params.delete(form.dataset.sizeParameter);
            params.set(form.dataset.pageParameter, '1');
            params.set('report', form.dataset.panel);
            const fields = [];
            for (const [name, value] of params) {
                const input = document.createElement('input');
                input.type = 'hidden';
                input.name = name;
                input.value = value;
                fields.push(input);
            }
            form.querySelector('[data-ui-size-params]').replaceChildren(...fields);
        });
        document.querySelectorAll('[data-ui-table-size]').forEach(select => {
            const url = new URL(window.location.href);
            url.searchParams.set(select.dataset.pageParameter, '1');
            url.searchParams.delete(select.dataset.sizeParameter);
            url.searchParams.set('report', select.dataset.panel);
            url.searchParams.set('panel', select.dataset.panel);
            const requestUrl = url.pathname + url.search;
            if (select.getAttribute('hx-get') !== requestUrl) {
                select.setAttribute('hx-get', requestUrl);
                htmx.process(select);
            }
        });
        const current = new URL(window.location.href);
        const applyState = (element, prefix, browserLink = false) => {
            const original = element.getAttribute('hx-get');
            if (!original) return;
            const url = new URL(browserLink ? element.href : original, current);
            for (const key of [...url.searchParams.keys()]) {
                if (!prefix || !key.startsWith(prefix + '_')) url.searchParams.delete(key);
            }
            for (const [key, value] of current.searchParams) {
                if (!prefix || !key.startsWith(prefix + '_')) url.searchParams.append(key, value);
            }
            if (browserLink) element.href = url.pathname + url.search + url.hash;
            const requestUrl = new URL(original, current).pathname + url.search;
            if (original !== requestUrl) {
                element.setAttribute('hx-get', requestUrl);
                htmx.process(element);
            }
        };
        document.querySelectorAll('[data-ui-state-prefix]').forEach(table => {
            table.querySelectorAll('a[hx-get]').forEach(link => applyState(link, table.dataset.uiStatePrefix, true));
            table.querySelectorAll('select[hx-get]').forEach(select => applyState(select, table.dataset.uiStatePrefix));
            applyState(table, null);
        });
        document.querySelectorAll('[data-ui-state-link]').forEach(link => applyState(link, null, true));
    };
    document.addEventListener('htmx:pushedIntoHistory', syncPaginationLinks);
    document.addEventListener('htmx:afterSwap', syncPaginationLinks);
})();
