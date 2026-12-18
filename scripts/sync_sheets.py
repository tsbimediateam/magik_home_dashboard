"""Rebuild data/leads.csv and data/call-center.csv, and refresh data/ad-spend.csv, from Google Sheets.

Runs in GitHub Actions on a schedule (see .github/workflows/sync-sheets.yml).
Reads the sheets with a Google service account whose key is in the
GOOGLE_SA_KEY secret; all three sheets must be shared with that account (Viewer).
"""
import csv
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

LSQ_SHEET_ID = '1HaofckLIbI6hfvhzgLXMxZdZPEIkV2FeSGqE59SYnTQ'
LSQ_TAB = 'Leads'
CALL_CENTER_SHEET_ID = '1X_t4qxFdUxvDabjVrIAcGjsHbXsxlBFxGMEQaTodbbE'
# Porter's scheduled export of Meta and Google spend (this month to date)
SPEND_SHEET_ID = '1-zznqQTK0GYmzpwxNRwt47GbevHnDRNAakNnge79X6E'
# Month tabs from this month on are read; earlier tabs, pivots and other tabs are ignored
FIRST_MONTH = (2026, 8)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
LEADS_CSV = os.path.join(ROOT, 'data', 'leads.csv')
CALL_CENTER_CSV = os.path.join(ROOT, 'data', 'call-center.csv')
SPEND_CSV = os.path.join(ROOT, 'data', 'ad-spend.csv')

LEADS_HEADER = [
    'Prospect ID', 'Contact First Name', 'Contact Last Name', 'Email ID', 'Phone Number', 'Contact Source',
    'Source Campaign', 'Source Medium', 'Source Content', 'Contact Stage', 'Created On Date', 'Created On Time',
    'Property City', 'Reason for Not able to Connect', 'Reason for Dead Lead', 'Store Location', 'Campaign', 'Ad Name', 'Meeting Type', 'No of BHK', 'Budget Range',
]
CALL_CENTER_HEADER = ['Sr. No', 'Month', 'Location', 'Lead Source', 'Phone number', 'QL month', 'Meeting Status', 'Meeting Date', 'Created On', 'Customer Name', 'Email', 'Meeting Type', 'Floor Plan', 'BHK', 'Budget', 'Budget Range']
SPEND_HEADER = ['Date', 'Platform', 'Campaign', 'Ad Set', 'Ad', 'Spend', 'Impressions', 'Clicks']

IST = dt.timedelta(hours=5, minutes=30)
MONTHS = {m: i for i, m in enumerate(
    ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}


# ---------- CRM leads ----------

def parse_created_on(value):
    """Return (YYYY-MM-DD, hh:mm:ss AM/PM) in India time for the three formats the sheet holds."""
    s = value.strip()
    # CRM export: 2026-10-06 05:04:57 PM (India time)
    m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2}) (\d{1,2}):(\d{2}):(\d{2}) ([AP]M)', s)
    if m:
        y, mo, d, h, mi, se, ap = m.groups()
        t = dt.datetime(int(y), int(mo), int(d), int(h) % 12 + (12 if ap == 'PM' else 0), int(mi), int(se))
        return t.strftime('%Y-%m-%d'), t.strftime('%I:%M:%S %p')
    # Zapier: 2026-12-10 12:15:03.000 or 2026-12-10 12:44:19 (UTC, 24-hour)
    m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})(?:\.\d+)?Z?', s)
    if m:
        t = dt.datetime(*map(int, m.groups())) + IST
        return t.strftime('%Y-%m-%d'), t.strftime('%I:%M:%S %p')
    # First import, saved by Excel: 06-10-2026 17:04 (India time, day first)
    m = re.fullmatch(r'(\d{2})-(\d{2})-(\d{4}) (\d{1,2}):(\d{2})', s)
    if m:
        d, mo, y, h, mi = map(int, m.groups())
        t = dt.datetime(y, mo, d, h, mi)
        return t.strftime('%Y-%m-%d'), t.strftime('%I:%M:%S %p')
    return s[:10], ''


BACKFILL = os.path.join(os.path.dirname(__file__), '..', 'data', 'meeting-type-backfill.csv')


def load_backfill():
    """Prospect ID -> Meeting Type for leads created before the sheet had that column."""
    try:
        with open(BACKFILL, newline='', encoding='utf-8') as f:
            return {r['Prospect ID']: r['Meeting Type'] for r in csv.DictReader(f)}
    except FileNotFoundError:
        return {}


NAME_FIX = os.path.join(os.path.dirname(__file__), '..', 'data', 'source-name-fix.csv')
LOOKS_LIKE_DATE = re.compile(r'\d{4}-\d{2}-\d{2}( 00:00:00)?')


def load_name_fix():
    """(Prospect ID, field) -> real campaign/ad name, from a CRM export. Sheets turned names
    ending in a date (e.g. '...-10Dec26') into dates; this puts the names back."""
    try:
        with open(NAME_FIX, newline='', encoding='utf-8') as f:
            return {(r['Prospect ID'], r['Field']): r['Value'] for r in csv.DictReader(f)}
    except FileNotFoundError:
        return {}


def build_leads(rows):
    """rows: the Leads tab as a list of lists, header first."""
    backfill = load_backfill()
    name_fix = load_name_fix()
    header = [h.strip() for h in rows[0]]
    leads = {}
    for raw in rows[1:]:
        r = {h: (raw[i].strip() if i < len(raw) and raw[i] is not None else '') for i, h in enumerate(header)}
        pid = r.get('Prospect ID', '')
        if not pid:
            continue
        date, time = parse_created_on(r.get('Created On', ''))
        out = {h: r.get(h, '') for h in LEADS_HEADER}
        out['Created On Date'], out['Created On Time'] = date, time
        # Tracking links sometimes leave "%25" for "%" in campaign names
        for h in ('Source Campaign', 'Source Medium', 'Source Content', 'Campaign', 'Ad Name'):
            if '%25' in out[h]:
                out[h] = urllib.parse.unquote(out[h])
        # Zapier sends "+91-9884575753"; Google Sheets reads it as the sum 91 - 9884575753 and
        # stores -9884575662. Undo the sum to get the real number back.
        if re.fullmatch(r'-\d{9,}', out['Phone Number']):
            out['Phone Number'] = '91 ' + str(91 - int(out['Phone Number']))
        for h in ('Source Campaign', 'Source Medium', 'Source Content'):
            if LOOKS_LIKE_DATE.fullmatch(out[h]):
                out[h] = name_fix.get((pid, h), '')
        if not out['Meeting Type']:
            out['Meeting Type'] = backfill.get(pid, '')
        leads[pid] = out  # a repeated Prospect ID keeps its last row
    return list(leads.values())


# ---------- LeadSquared API (used instead of the Zapier sheet when LSQ_* secrets are set) ----------

LSQ_FROM = '2026-08-01 00:00:00'  # UTC; matches FIRST_MONTH
LSQ_PAGE = 1000


def lsq_rows(host, access_key, secret_key):
    """All leads created since LSQ_FROM, as a list of lists with the sheet's header first,
    so build_leads treats them exactly like rows from the Zapier sheet."""
    import requests
    host = re.sub(r'^https?://', '', host.strip()).split('/')[0].strip()  # keep just the host name
    base = f"https://{host}/v2/LeadManagement.svc"
    auth = {'accessKey': access_key, 'secretKey': secret_key}
    meta = requests.get(f'{base}/LeadsMetaData.Get', params=auth, timeout=60)
    meta.raise_for_status()
    schema = {}  # display name -> schema name
    for f in meta.json():
        schema.setdefault(f.get('DisplayName', '').strip(), f.get('SchemaName'))
    wanted = [h for h in LEADS_HEADER if h not in ('Created On Date', 'Created On Time')] + ['Created On']
    schema['Prospect ID'] = schema.get('Prospect ID') or 'ProspectID'
    schema['Created On'] = schema.get('Created On') or 'CreatedOn'
    missing = [h for h in wanted if not schema.get(h)]
    if missing:
        print('LeadSquared fields not found:', ', '.join(missing))
    cols = [h for h in wanted if schema.get(h)]
    rows, page = [cols], 1
    while True:
        body = {
            'Parameter': {'LookupName': 'CreatedOn', 'LookupValue': LSQ_FROM, 'SqlOperator': '>='},
            'Columns': {'Include_CSV': ','.join(schema[h] for h in cols)},
            'Sorting': {'ColumnName': 'CreatedOn', 'Direction': '1'},
            'Paging': {'PageIndex': page, 'PageSize': LSQ_PAGE},
        }
        res = requests.post(f'{base}/Leads.Get', params=auth, json=body, timeout=120)
        res.raise_for_status()
        batch = res.json() or []
        for lead in batch:
            if 'LeadPropertyList' in lead:
                lead = {p['Attribute']: p.get('Value') for p in lead['LeadPropertyList']}
            rows.append([str(lead.get(schema[h]) or '') for h in cols])
        if len(batch) < LSQ_PAGE:
            return rows
        page += 1


def lead_rows(session):
    """Leads straight from LeadSquared when its keys are set; otherwise (or if that fails) the Zapier sheet."""
    host, key, secret = (os.environ.get(k, '') for k in ('LSQ_HOST', 'LSQ_ACCESS_KEY', 'LSQ_SECRET_KEY'))
    if host and key and secret:
        try:
            rows = lsq_rows(host, key, secret)
            print(f'LeadSquared API: {len(rows) - 1} leads')
            return rows
        except Exception as e:  # keep the dashboard updating from the sheet
            res = getattr(e, 'response', None)
            detail = f'{res.status_code} at {res.url.split("?")[0]}: {res.text[:300]}' if res is not None else type(e).__name__
            print(f'LeadSquared API failed ({detail}); using the Zapier sheet instead.')
    return get_values(session, LSQ_SHEET_ID, LSQ_TAB)


# ---------- Call center ----------

def month_of_tab(title):
    """'Aug2026', 'Sept2026', "Dec'2026" -> (2026, 8) etc.; None for other tabs."""
    m = re.fullmatch(r"([A-Za-z]+)['’ ]*(\d{4})", title.strip())
    if not m or m.group(1)[:3].lower() not in MONTHS:
        return None
    return int(m.group(2)), MONTHS[m.group(1)[:3].lower()]


def serial_to_date(v):
    return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(v)))


def clean_phone_cell(raw):
    """A phone can come through as a number, a number Excel formatted as a date, or text."""
    if isinstance(raw, (int, float)):
        return str(int(raw))
    s = str(raw or '').strip()
    return str(int(float(s))) if re.fullmatch(r'\d+(\.0+)?|\d(\.\d+)?E\+\d+', s) else s


def ql_month(raw):
    if isinstance(raw, (int, float)):
        return serial_to_date(raw).strftime('%b-%Y')
    return str(raw or '').strip().replace('Noc-', 'Nov-')


def meeting_date(raw):
    """The 'Meeting Scheduled' cell: a sheet date number or text like '2-Dec-2026' -> 'YYYY-MM-DD', else ''."""
    if isinstance(raw, (int, float)):
        return serial_to_date(raw).isoformat() if 40000 < raw < 60000 else ''
    s = re.sub(r'\s+', ' ', str(raw or '')).strip().replace('Sept', 'Sep')
    for f in ('%d-%b-%Y', '%d-%B-%Y', '%d %b %Y', '%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%d-%b-%y', '%d/%m/%y'):
        try:
            return dt.datetime.strptime(s, f).date().isoformat()
        except ValueError:
            pass
    return ''


def build_call_center(tabs):
    """tabs: list of (title, rows) with unformatted values (numbers stay numbers), in sheet order."""
    month_tabs = [(month_of_tab(t), rows) for t, rows in tabs if month_of_tab(t)]
    month_tabs = sorted([x for x in month_tabs if x[0] >= FIRST_MONTH], key=lambda x: x[0])
    records = []
    for (y, mo), rows in month_tabs:
        header = [str(h or '').strip() for h in rows[0]]
        col = {h: i for i, h in enumerate(header) if h}
        get = lambda r, n: r[col[n]] if n in col and col[n] < len(r) else ''
        label = dt.date(y, mo, 1).strftime('%b-%y')
        date_col = next((h for h in header if h.lower() in ('meeting scheduled', 'meeting done')), '')
        type_col = next((h for h in header if h.lower() == 'meeting type'), '')
        plan_col = next((h for h in header if h.lower().replace(' ', '') == 'floorplan'), '')
        bhk_col = next((h for h in header if h.lower() == 'bhk'), '')
        budget_col = next((h for h in header if h.lower() in ('budget range', 'budget')), '')
        br_col = next((h for h in header if h.lower() == 'br'), '')  # the team's budget bucket, e.g. "7 to 10L"
        for r in rows[1:]:
            phone = clean_phone_cell(get(r, 'Phone number'))
            if not phone:
                continue  # empty rows and summary rows under the table
            records.append({
                'Month': label,
                'Location': str(get(r, 'Location') or '').strip(),
                'Lead Source': str(get(r, 'Lead Source') or '').strip(),
                'Phone number': phone,
                'QL month': ql_month(get(r, 'QL month')),
                'Meeting Status': str(get(r, 'Meeting Status') or '').strip(),
                # The meeting's date column is "Meeting Scheduled" (Aug: "Meeting scheduled", Sept: "Meeting Done")
                'Meeting Date': meeting_date(get(r, date_col)),
                'Created On': meeting_date(get(r, 'Created on')),
                'Customer Name': str(get(r, 'Customer Name') or '').strip(),
                'Email': str(get(r, 'Customer Email Id') or '').strip(),
                'Meeting Type': str(get(r, type_col) or '').strip(),
                'Floor Plan': str(get(r, plan_col) or '').strip(),
                'BHK': str(get(r, bhk_col) or '').strip(),
                'Budget': str(get(r, budget_col) or '').strip(),
                'Budget Range': str(get(r, br_col) or '').strip(),
            })
    # A lead in several months gets the status from its latest month on every row
    real_phone = lambda p: len(re.sub(r'\D', '', p)) >= 8
    latest = {x['Phone number']: x['Meeting Status'] for x in records if real_phone(x['Phone number'])}
    # ...and the latest meeting date that was filled in
    latest_date = {x['Phone number']: x['Meeting Date'] for x in records if real_phone(x['Phone number']) and x['Meeting Date']}
    latest_type = {x['Phone number']: x['Meeting Type'] for x in records if real_phone(x['Phone number']) and x['Meeting Type']}
    # BHK and budget: the latest value filled in for the phone
    latest_more = {}
    for x in records:
        if real_phone(x['Phone number']):
            d = latest_more.setdefault(x['Phone number'], {})
            d.update({k: x[k] for k in ('BHK', 'Budget', 'Budget Range') if x[k]})
    for i, x in enumerate(records, 1):
        x['Sr. No'] = str(i)
        x.update(latest_more.get(x['Phone number'], {}))
        x['Meeting Type'] = latest_type.get(x['Phone number'], x['Meeting Type'])
        x['Meeting Status'] = latest.get(x['Phone number'], x['Meeting Status'])
        x['Meeting Date'] = latest_date.get(x['Phone number'], x['Meeting Date'])
    return records


# ---------- Ad spend ----------

def campaign_key(name):
    return re.sub(r'[\s\-_+\u200b]+', '', str(name)).lower()


def load_leadgen():
    path = os.path.join(ROOT, 'data', 'leadgen-campaigns.csv')
    if not os.path.exists(path):
        return set()
    with open(path, newline='', encoding='utf-8') as f:
        return {campaign_key(r['Campaign']) for r in csv.DictReader(f)}


def merge_spend(existing, rows):
    """Replace the days the Porter sheet covers and keep every older day already saved.

    Porter's free plan only exports this month to date, so earlier history lives in data/ad-spend.csv.
    """
    header = [h.strip() for h in rows[0]]
    col = {h: i for i, h in enumerate(header)}
    get = lambda r, n: str(r[col[n]]).strip() if n in col and col[n] < len(r) and r[col[n]] is not None else ''
    platforms = {'meta ads': 'Meta', 'google ads': 'Google'}
    fresh = {}
    for r in rows[1:]:
        date, platform = get(r, 'Date'), platforms.get(get(r, 'Blended Data source name').lower())
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not platform:
            continue
        try:
            spend = float(get(r, 'Blended Ad Spend') or 0)
            # Impressions and clicks are read when the Porter export has them (any of these column names)
            num = lambda *names: float(next((get(r, n) for n in names if get(r, n)), '') or 0)
            impr = num('Blended Impressions', 'Blended Ads impressions', 'Impressions')
            clicks = num('Blended Link Clicks', 'Link Clicks', 'Blended Clicks', 'Clicks')
        except ValueError:
            continue
        # Google rows have ad groups, not ad sets; only Meta is tracked at ad level
        adset = get(r, 'Blended Ad Set Name') if platform == 'Meta' else ''
        ad = get(r, 'Blended Ad Name') if platform == 'Meta' else ''
        k = (date, platform, get(r, 'Blended Campaign Name'), adset, ad)
        cur = fresh.get(k, (0, 0, 0))
        fresh[k] = (cur[0] + spend, cur[1] + impr, cur[2] + clicks)
    if not fresh:
        return None
    first, last = min(k[0] for k in fresh), max(k[0] for k in fresh)
    kept = [r for r in existing if not first <= r['Date'] <= last]
    new = [dict(zip(SPEND_HEADER, list(k) + [f'{v[0]:.2f}', f'{v[1]:.0f}' if v[1] else '', f'{v[2]:.0f}' if v[2] else '']))
           for k, v in fresh.items() if any(v)]
    # Only Meta lead gen campaigns count (data/leadgen-campaigns.csv); sofa, brand, traffic, engagement and
    # WhatsApp campaigns are left out everywhere. Google is not filtered.
    leadgen = load_leadgen()
    ok = lambda r: 'sofa' not in r['Campaign'].lower() and (
        r['Platform'] != 'Meta' or not leadgen or campaign_key(r['Campaign']) in leadgen)
    return sorted([r for r in kept + new if ok(r)], key=lambda r: (r['Date'], r['Platform'], r['Campaign'], r['Ad Set'], r['Ad']))


# ---------- Google Sheets ----------

def sheets_session():
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    info = json.loads(os.environ['GOOGLE_SA_KEY'])
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=['https://www.googleapis.com/auth/spreadsheets.readonly'])
    return AuthorizedSession(creds)


def get_values(session, sheet_id, rng, render='FORMATTED_VALUE'):
    url = f'https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values/{urllib.parse.quote(rng)}'
    res = session.get(url, params={'valueRenderOption': render})
    res.raise_for_status()
    return res.json().get('values', [])


def tab_titles(session, sheet_id):
    res = session.get(f'https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}',
                      params={'fields': 'sheets.properties.title'})
    res.raise_for_status()
    return [s['properties']['title'] for s in res.json()['sheets']]


def write_csv(path, header, rows):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=header, restval='')
        w.writeheader()
        w.writerows(rows)


# ---------- Lead sources shown on the dashboard ----------
# Only Meta, Google, Organic, Inbound call, Website and Toll-free leads are shown.
# Returns the name to store (spellings merged), or None to leave the lead out.
def lead_source(raw):
    s = str(raw or '').strip()
    k = s.lower()
    if k == 'fb lead ads':
        return 'FB Lead Ads'  # kept apart: these leads take their campaign and ad from other columns
    if k in ('meta', 'fb', 'facebook', 'online paid - meta') or k.startswith('ct-fb-') or 'meta ad' in k:
        return 'Meta'
    if k == 'google':
        return 'Google'
    if k == 'organic':
        return 'Organic'
    if k in ('inbound phone call', 'inbound'):
        return 'Inbound Phone call'
    if k == 'website':
        return 'Website'
    if k.replace(' ', '-') == 'toll-free':
        return 'Toll-free'
    return None


def keep_sources(leads, calls):
    leads = [dict(l, **{'Contact Source': lead_source(l['Contact Source'])}) for l in leads if lead_source(l['Contact Source'])]
    phones = {re.sub(r'\D', '', l['Phone Number'])[-10:] for l in leads}
    kept = []
    for c in calls:
        src = str(c.get('Lead Source') or '').strip()
        k = src.lower()
        if k.startswith('fb lead ad'):
            name = 'FB Lead Ads'
        else:
            name = lead_source(src)
        if name:
            kept.append(dict(c, **{'Lead Source': name}))
        elif not src and re.sub(r'\D', '', str(c.get('Phone number') or ''))[-10:] in phones:
            kept.append(c)  # no source written: keep it when the phone belongs to a kept lead
    return leads, kept


def main():
    session = sheets_session()
    leads = build_leads(lead_rows(session))
    tabs = [(t, get_values(session, CALL_CENTER_SHEET_ID, f"'{t}'", render='UNFORMATTED_VALUE'))
            for t in tab_titles(session, CALL_CENTER_SHEET_ID) if month_of_tab(t)]
    calls = build_call_center(tabs)
    # A call center row's Created On is typed by hand; use the lead's created date from the CRM when the phone matches
    crm_created = {re.sub(r'\D', '', l['Phone Number'])[-10:]: l['Created On Date'] for l in leads if l['Created On Date']}
    for c in calls:
        d = crm_created.get(re.sub(r'\D', '', str(c.get('Phone number') or ''))[-10:])
        if d:
            c['Created On'] = d
    leads, calls = keep_sources(leads, calls)
    # Guard against writing an empty file if a sheet comes back blank
    if len(leads) < 100 or len(calls) < 30:
        sys.exit(f'Too few rows read (leads {len(leads)}, call center {len(calls)}); data left unchanged.')
    write_csv(LEADS_CSV, LEADS_HEADER, leads)
    write_csv(CALL_CENTER_CSV, CALL_CENTER_HEADER, calls)
    print(f'leads {len(leads)}, call center {len(calls)}')
    with open(SPEND_CSV, newline='', encoding='utf-8') as f:
        existing = list(csv.DictReader(f))
    spend_tab = tab_titles(session, SPEND_SHEET_ID)[0]
    spend = merge_spend(existing, get_values(session, SPEND_SHEET_ID, f"'{spend_tab}'"))
    if spend is None:
        print('Ad spend sheet is empty; spend left unchanged.')
    else:
        write_csv(SPEND_CSV, SPEND_HEADER, spend)
        print(f'ad spend rows {len(spend)}')
    # The dashboard shows this as "Last updated", so it moves on every run even when no data changed
    with open(os.path.join(ROOT, 'data', 'last-sync.txt'), 'w') as f:
        f.write(dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') + '\n')


if __name__ == '__main__':
    main()
