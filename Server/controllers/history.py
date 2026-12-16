"""Administrator views of reports ordered by server receipt."""
import csv
import io
import re
from contextlib import closing
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response

# Modern Asia/Seoul dates use UTC+09, including on hosts without tzdata.
KST = timezone(timedelta(hours=9))
UNKNOWN = {'', 'to be filled by o.e.m', 'default string', 'system serial number',
           '0', 'none', 'n/a', '123456789', 'not specified', 'not applicable',
           'unknown', 'null', 'not available', 'oem', '시리얼 불명'}
COLUMNS = ('serial', 'serial_unknown', 'hostname', 'model', 'device_ids', 'first_seen',
           'last_seen', 'last_stage', 'last_status', 'last_error_code', 'report_count')


def unknown(serial):
    return ' '.join((serial or '').lower().split()).rstrip('.') in UNKNOWN


def midnight(value):
    if not value or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError
    return datetime.combine(date.fromisoformat(value), datetime.min.time(), KST)


def period(day: str | None = Query(None, alias='date'),
           start: str | None = Query(None, alias='from'),
           to: str | None = None):
    try:
        if day is not None:
            if start is not None or to is not None:
                raise ValueError
            start = to = day
        left, right = midnight(start), midnight(to) + timedelta(days=1)
        if left >= right:
            raise ValueError
        return tuple(t.astimezone(timezone.utc).isoformat(timespec='microseconds')
                     for t in (left, right))
    except (ValueError, OverflowError):
        raise HTTPException(422, 'Use date or an inclusive from/to range (YYYY-MM-DD)')


def summarize(rows):
    groups = {}
    for row in rows:
        missing = unknown(row['serial'])
        key = (missing, row['device_id'] if missing else row['serial'].lower())
        if key not in groups:
            groups[key] = dict(device_ids={}, first_seen=row['received_at'], report_count=0)
        group = groups[key]
        group['device_ids'][row['device_id']] = None
        group['report_count'] += 1
        group.update(serial='시리얼 불명' if missing else row['serial'], serial_unknown=missing,
                     hostname=row['hostname'], model=row['model'], last_seen=row['received_at'],
                     last_stage=row['stage'], last_status=row['status'], last_error_code=row['error_code'])
    for group in groups.values():
        group['device_ids'] = list(group['device_ids'])
    return list(groups.values())


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def history_router(connect, admin):
    routes = APIRouter(prefix='/api/admin/history', dependencies=[Depends(admin)])

    def devices(bounds=Depends(period)):
        with closing(connect()) as db:
            return summarize(db.execute('''SELECT * FROM device_report_history
                WHERE received_at >= ? AND received_at < ? ORDER BY received_at, rowid''', bounds))

    @routes.get('')
    def daily(rows=Depends(devices)):
        return {'devices': rows}

    @routes.get('/serial')
    def history(serial: str = Query(min_length=1, max_length=160)):
        if unknown(serial):
            raise HTTPException(422, 'A known serial is required')
        with closing(connect()) as db:
            rows = db.execute('''SELECT * FROM device_report_history
                WHERE serial = ? COLLATE NOCASE ORDER BY received_at, rowid''', (serial.strip(),))
            return {'reports': [dict(row, serial_unknown=False) for row in rows]}

    @routes.get('/csv')
    def download(rows=Depends(devices)):
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        writer.writerow(COLUMNS)
        for row in rows:
            record = dict(row, device_ids='|'.join(row['device_ids']))
            writer.writerow(csv_cell(record[name]) for name in COLUMNS)
        return Response(output.getvalue().encode('utf-8-sig'), media_type='text/csv',
                        headers={'Content-Disposition': 'attachment; filename="device-history.csv"'})

    return routes
