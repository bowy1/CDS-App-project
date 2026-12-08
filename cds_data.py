"""Read CDS spread curves exported from S&P Capital IQ Pro. No Streamlit code here.

Expected file layout (one company per file, as exported from Capital IQ Pro):

    Source: S&P Capital IQ Pro - <Company name> (<EXCHANGE:TICKER>) - Credit Default Swaps - <contract> - <quote type> (bps)
    Tenor,<MM/DD/YYYY>,<MM/DD/YYYY>,...
    0M,<bp>,<bp>,...
    3M,...
    1Y,...

Also accepted: a table with one company per row (several companies, one quote date):

    Source: S&P Capital IQ Pro, Credit Default Swaps, <contract>, <quote type> (bps), as of MM/DD/YYYY. ...
    <blank line>
    Company,Ticker,Coupon (bp),0M,3M,...,1Y,...,10Y,...
    <one row per company>
    <blank line>   (anything after the first blank line below the header is ignored)

Also accepted: a history table, one row per company per quote date (parse_capiq_history):

    Date,Company,Ticker,Coupon,1Y,3Y,5Y,7Y,10Y
    2023-11-30,<company>,<ticker>,100,<bp>,...

parse_capiq_file() reads any of these layouts and returns a list of curves.

Units: spreads in basis points (bp); tenors converted to years (3M -> 0.25, 10Y -> 10.0);
quote dates as pandas Timestamps. Blank cells become NaN.
Capital IQ "Conventional Spread" quotes are converted from upfront prices with a flat hazard
curve and 40% recovery; the model treats them as par spreads, which is an approximation.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from cds_model import MATURITIES

MAX_COMPS = 10  # most companies compared at once
_TENOR_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([MY])\s*$", re.IGNORECASE)
_NAME_RE = re.compile(r"^(.*?)\s*\(([^()]+)\)\s*$")


@dataclass
class CdsCurveFile:
    """One company's CDS spread history from a Capital IQ export.

    spreads: DataFrame of spreads in bp; index = tenor in years (float), columns = quote dates.
    """

    entity: str
    ticker: str  # e.g. "NYSE:KO"; "" if the header has none
    contract: str  # e.g. "KO Sr. Unsecured USD XR14 Coupon 100"
    quote_type: str  # e.g. "Conventional Spread Mid (bps)"
    source: str  # the full first line of the file
    spreads: pd.DataFrame
    file_name: str = ""

    @property
    def label(self) -> str:
        """Short name for charts: the ticker symbol, else the company name, else the file name."""
        if self.ticker:
            return self.ticker.split(":")[-1]
        return self.entity or Path(self.file_name).stem

    @property
    def dates(self) -> list:
        """Quote dates in the file, newest first."""
        return sorted(self.spreads.columns, reverse=True)

    def model_spreads(self, date=None) -> list[float]:
        """Spreads in bp for the model tenors (1, 3, 5, 7, 10 years) on `date` (default: newest).

        Raises ValueError if the date is not in the file or a model tenor is missing.
        """
        date = self.dates[0] if date is None else pd.Timestamp(date)
        if date not in self.spreads.columns:
            raise ValueError(f"{self.label}: no quotes on {date:%Y-%m-%d}")
        col = self.spreads[date]
        missing = [T for T in MATURITIES if T not in col.index or pd.isna(col.get(float(T)))]
        if missing:
            raise ValueError(f"{self.label}: missing {', '.join(f'{T}Y' for T in missing)} "
                             f"spread on {date:%Y-%m-%d}")
        return [float(col[float(T)]) for T in MATURITIES]

    def latest_complete_date(self):
        """Newest quote date with all model tenors (1, 3, 5, 7, 10 years) quoted, else None.

        A blank newest row (e.g. a series that stopped before the export date) falls back to the
        last complete date instead of dropping the company.
        """
        for d in self.dates:
            col = self.spreads[d]
            if all(float(T) in col.index and pd.notna(col[float(T)]) for T in MATURITIES):
                return d
        return None

    def model_history(self, until=None) -> tuple[dict, list]:
        """Model-tenor spreads (bp) on every quote date up to `until` (default: all dates).

        Returns ({date: [1Y, 3Y, 5Y, 7Y, 10Y spreads]} oldest first, [dates left out because a
        model tenor is missing]).
        """
        until = pd.Timestamp(until) if until is not None else None
        out, skipped = {}, []
        for d in sorted(self.spreads.columns):
            if until is not None and d > until:
                continue
            try:
                out[d] = self.model_spreads(d)
            except ValueError:
                skipped.append(d)
        return out, skipped


def tenor_to_years(tenor: str) -> float:
    """Convert a tenor label to years: '3M' -> 0.25, '10Y' -> 10.0. Raises ValueError otherwise."""
    m = _TENOR_RE.match(str(tenor))
    if not m:
        raise ValueError(f"Unrecognised tenor '{tenor}' (expected e.g. 6M or 5Y)")
    n = float(m.group(1))
    return n / 12.0 if m.group(2).upper() == "M" else n


def _parse_source_line(line: str) -> tuple[str, str, str, str]:
    """Split the 'Source:' header into (entity, ticker, contract, quote type)."""
    parts = [p.strip() for p in line.split(" - ")]
    entity = ticker = contract = quote_type = ""
    for i, p in enumerate(parts):
        m = _NAME_RE.match(p)
        if m and ":" in m.group(2):
            entity, ticker = m.group(1).strip(), m.group(2).strip()
            rest = parts[i + 1:]
            if rest and rest[0].lower() == "credit default swaps":
                rest = rest[1:]
            if len(rest) >= 2:
                contract, quote_type = " - ".join(rest[:-1]), rest[-1]
            elif rest:
                quote_type = rest[0]
            break
    return entity, ticker, contract, quote_type


def _read_text(data, file_name: str) -> tuple[str, str]:
    """Return (text, file name) from a path, bytes or text."""
    # Text with a line break is file contents, not a path (is_file() can raise on long text)
    if isinstance(data, Path) or (isinstance(data, str) and "\n" not in data
                                  and len(data) < 4096 and Path(data).is_file()):
        return Path(data).read_text(encoding="utf-8-sig"), file_name or Path(data).name
    if isinstance(data, bytes):
        return data.decode("utf-8-sig"), file_name
    return str(data), file_name


def _check_spreads(spreads: pd.DataFrame, where: str) -> None:
    """Raise ValueError for negative spreads or no 1Y-10Y quotes at all."""
    if (spreads < 0).any().any():
        raise ValueError(f"{where}: negative spreads")
    if not np.isfinite(spreads.reindex([float(T) for T in MATURITIES]).to_numpy()).any():
        raise ValueError(f"{where}: no 1Y-10Y spreads found")


def parse_capiq_table(data, file_name: str = "") -> list[CdsCurveFile]:
    """Parse a 'one company per row' table (header 'Company,Ticker,...,1Y,...,10Y,...').

    The quote date comes from 'as of MM/DD/YYYY' in the lines above the header, else from a
    YYYY-MM-DD date in the file name. Only the block under the header is read, up to the first
    blank line. Raises ValueError if the header, the tenor columns or the date are missing, or
    a spread is not a non-negative number.
    """
    text, file_name = _read_text(data, file_name)
    where = file_name or "File"
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines)
                  if ln.strip().lower().startswith("company,")), None)
    if start is None:
        raise ValueError(f"{where}: no 'Company,...' header row")
    end = next((i for i in range(start + 1, len(lines)) if not lines[i].strip()), len(lines))
    above = " ".join(lines[:start])
    source = next((ln.strip() for ln in lines[:start] if ln.strip()), "")

    m = re.search(r"as of\s+(\d{1,2}/\d{1,2}/\d{4})", above, re.IGNORECASE)
    if m:
        date = pd.to_datetime(m.group(1), format="%m/%d/%Y")
    else:
        m = re.search(r"(\d{4}-\d{2}-\d{2})", file_name)
        if not m:
            raise ValueError(f"{where}: no quote date ('as of MM/DD/YYYY' or YYYY-MM-DD in the "
                             "file name)")
        date = pd.Timestamp(m.group(1))

    # Contract and quote type from the comma-separated source line, when present
    parts = [p.strip() for p in source.split(" as of")[0].split(",")]
    contract = next((p for p in parts if re.search(r"unsecured|subordinated|XR|MR|CR", p)), "")
    quote_type = next((p for p in parts if "spread" in p.lower()), "")

    table = pd.read_csv(io.StringIO("\n".join(lines[start:end])), dtype=str)
    table.columns = [c.strip() for c in table.columns]
    tenor_cols = [c for c in table.columns if _TENOR_RE.match(c)]
    if not tenor_cols:
        raise ValueError(f"{where}: no tenor columns (e.g. 1Y, 5Y) in the header")
    years = [tenor_to_years(c) for c in tenor_cols]
    coupon_col = next((c for c in table.columns if c.lower().startswith("coupon")), None)

    curves = []
    for _, row in table.iterrows():
        entity = str(row.get("Company", "")).strip()
        ticker = str(row.get("Ticker", "") or "").strip()
        ticker = "" if ticker.lower() == "nan" else ticker
        name = ticker or entity
        try:
            vals = pd.to_numeric(row[tenor_cols].str.strip(), errors="raise").to_numpy(float)
        except (ValueError, TypeError):
            raise ValueError(f"{where}: {name}: spreads must be numbers (bp)") from None
        spreads = pd.DataFrame({date: vals}, index=years).sort_index()
        _check_spreads(spreads, f"{where}: {name}")
        c_contract = contract
        if coupon_col and pd.notna(row[coupon_col]):
            c_contract = f"{contract}, coupon {row[coupon_col].strip()} bp".lstrip(", ")
        curves.append(CdsCurveFile(entity or name, ticker, c_contract, quote_type, source,
                                   spreads, file_name))
    if not curves:
        raise ValueError(f"{where}: no company rows under the header")
    return curves


def _parse_dates(values, where: str) -> pd.DatetimeIndex:
    """Parse dates written as YYYY-MM-DD or MM/DD/YYYY. Raises ValueError otherwise."""
    values = [str(v).strip() for v in values]
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return pd.DatetimeIndex(pd.to_datetime(values, format=fmt))
        except (ValueError, TypeError):
            continue
    raise ValueError(f"{where}: dates must be YYYY-MM-DD or MM/DD/YYYY")


def parse_capiq_history(data, file_name: str = "") -> list[CdsCurveFile]:
    """Parse a history table: one row per company per quote date.

        Date,Company,Ticker,Coupon,1Y,3Y,5Y,7Y,10Y
        2023-11-30,Microsoft Corporation,MSFT,100,5.700,19.572,37.548,50.590,59.891
        ...

    Rows are grouped by Ticker (else Company); each company becomes one curve whose spreads
    table has one column per quote date, the same shape as parse_capiq_cds returns.
    An optional 'Source: ...' line above the header, in the same comma-separated form as the
    one-company-per-row table, supplies the contract and quote type.
    Spreads in bp; dates YYYY-MM-DD or MM/DD/YYYY; blank cells become NaN.
    Raises ValueError for missing Date/tenor columns, unreadable dates, non-numeric or negative
    spreads, or the same company listed twice on one date.
    """
    text, file_name = _read_text(data, file_name)
    where = file_name or "File"
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().lower().startswith("date,")), None)
    if start is None:
        raise ValueError(f"{where}: no 'Date,...' header row")
    source = next((ln.strip() for ln in lines[:start] if ln.strip()), "")
    # Contract and quote type from a comma-separated source line, when present (as in
    # parse_capiq_table); without one both stay unknown and quote_metadata_warnings says so
    parts = [p.strip() for p in source.split(" as of")[0].split(",")]
    src_contract = next((p for p in parts if re.search(r"unsecured|subordinated|XR|MR|CR", p)), "")
    quote_type = next((p for p in parts if "spread" in p.lower()), "")
    table = pd.read_csv(io.StringIO("\n".join(lines[start:])), dtype=str).dropna(how="all")
    table.columns = [c.strip() for c in table.columns]
    tenor_cols = [c for c in table.columns if _TENOR_RE.match(c)]
    if not tenor_cols:
        raise ValueError(f"{where}: no tenor columns (e.g. 1Y, 5Y) in the header")
    if table.empty:
        raise ValueError(f"{where}: no rows under the header")
    table["Date"] = _parse_dates(table[table.columns[0]], where)
    for col in ("Company", "Ticker"):
        table[col] = table[col].fillna("").str.strip() if col in table else ""
    table["_key"] = table["Ticker"].where(table["Ticker"] != "", table["Company"])
    coupon_col = next((c for c in table.columns if c.lower().startswith("coupon")), None)

    curves = []
    for key, rows in table.groupby("_key", sort=False):
        name = key or "Unknown"
        dup = rows["Date"][rows["Date"].duplicated()]
        if len(dup):
            raise ValueError(f"{where}: {name}: two rows for {dup.iloc[0]:%Y-%m-%d}")
        try:
            vals = rows[tenor_cols].apply(lambda s: pd.to_numeric(s.str.strip(), errors="raise"))
        except (ValueError, TypeError):
            raise ValueError(f"{where}: {name}: spreads must be numbers (bp)") from None
        spreads = pd.DataFrame(vals.to_numpy(float).T, index=[tenor_to_years(c) for c in tenor_cols],
                               columns=list(rows["Date"])).sort_index()
        spreads = spreads[sorted(spreads.columns)]
        _check_spreads(spreads, f"{where}: {name}")
        contract = src_contract
        if coupon_col:
            coupons = sorted({c.strip() for c in rows[coupon_col].dropna()})
            if coupons:
                contract = f"{src_contract}, coupon {'/'.join(coupons)} bp".lstrip(", ")
        entity = rows["Company"].iloc[0] or name
        curves.append(CdsCurveFile(entity, rows["Ticker"].iloc[0], contract, quote_type, source,
                                   spreads, file_name))
    return curves


def parse_capiq_file(data, file_name: str = "") -> list[CdsCurveFile]:
    """Read any of the three Capital IQ layouts and return a list of curves (one per company).

    'Tenor,...' header -> one company with one column per quote date (parse_capiq_cds);
    'Company,...' header -> one company per row, one quote date (parse_capiq_table);
    'Date,...' header -> one row per company per date, a history (parse_capiq_history).
    """
    text, file_name = _read_text(data, file_name)
    for ln in text.splitlines():
        low = ln.strip().lower()
        if low.startswith("tenor,"):
            return [parse_capiq_cds(text, file_name)]
        if low.startswith("company,"):
            return parse_capiq_table(text, file_name)
        if low.startswith("date,"):
            return parse_capiq_history(text, file_name)
    raise ValueError(f"{file_name or 'File'}: no 'Tenor,...', 'Company,...' or 'Date,...' header "
                     "row; is this a Capital IQ CDS export?")


def _contract_family(contract: str) -> str:
    """Normalize a recognizable contract while ignoring company prefixes and coupon values."""
    without_coupon = re.sub(
        r"\bcoupon\s+\d+(?:\.\d+)?\s*(?:bp|bps)?\b", "", contract.casefold()
    )
    match = re.search(
        r"(?:(?:sr\.?\s+)?unsecured|senior\s+unsecured|subordinated)\b.*", without_coupon
    )
    return re.sub(r"[^a-z0-9]+", " ", match.group(0)).strip() if match else ""


def quote_metadata_warnings(sources: dict[str, list[CdsCurveFile]]) -> list[str]:
    """Describe missing source terms and differing quote types across included files."""
    warnings = []
    missing = sorted(
        name for name, curves in sources.items()
        if not curves or any(not _contract_family(c.contract or "") or not (c.quote_type or "").strip()
                             for c in curves)
    )
    if missing:
        warnings.append("Contract and/or quote type is not stated in: " + ", ".join(missing))

    contracts = sorted({
        _contract_family(c.contract or "")
        for curves in sources.values() for c in curves if _contract_family(c.contract or "")
    })
    if len(contracts) > 1:
        warnings.append("Multiple contract types are present: " + ", ".join(contracts))

    quote_types = sorted({
        re.sub(r"\s*\(bps?\)\s*$", "", c.quote_type.strip().casefold()).strip()
        for curves in sources.values() for c in curves if (c.quote_type or "").strip()
    })
    if len(quote_types) > 1:
        warnings.append("Multiple quote types are present: " + ", ".join(quote_types))
    return warnings


def parse_capiq_cds(data, file_name: str = "") -> CdsCurveFile:
    """Parse a Capital IQ CDS export. `data` is a path, bytes or text.

    Raises ValueError if the file has no 'Tenor' header row, unreadable dates or tenors,
    non-numeric or negative spreads, or no 1Y-10Y quotes at all.
    """
    text, file_name = _read_text(data, file_name)
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.strip().lower().startswith("tenor,")), None)
    if start is None:
        raise ValueError(f"{file_name or 'File'}: no 'Tenor,...' header row; is this a Capital IQ "
                         "CDS export?")
    source = next((ln.strip() for ln in lines[:start] if ln.strip()), "")
    entity, ticker, contract, quote_type = _parse_source_line(source)

    raw = pd.read_csv(io.StringIO("\n".join(lines[start:])), index_col=0, dtype=str)
    raw = raw.dropna(how="all")
    try:
        cols = pd.to_datetime([c.strip() for c in raw.columns], format="%m/%d/%Y")
    except (ValueError, TypeError) as err:
        raise ValueError(f"{file_name or 'File'}: date columns must be MM/DD/YYYY ({err})") from None
    try:
        spreads = raw.apply(lambda s: pd.to_numeric(s.str.strip(), errors="raise"))
    except (ValueError, TypeError):
        raise ValueError(f"{file_name or 'File'}: spreads must be numbers (bp)") from None
    spreads.columns = cols
    spreads.index = [tenor_to_years(t) for t in spreads.index]
    spreads = spreads.sort_index()
    spreads = spreads.loc[:, ~spreads.columns.duplicated()]
    _check_spreads(spreads, file_name or "File")
    if not entity:
        entity = Path(file_name).stem if file_name else "Unknown"
    return CdsCurveFile(entity, ticker, contract, quote_type, source, spreads, file_name)


MERGE_TOL_BP = 0.01  # two files "agree" on a quote if they differ by at most this (bp)


def merge_curves(curves: list[CdsCurveFile]) -> tuple[list[CdsCurveFile], list[str]]:
    """Combine curves for the same company from different files, keeping every quote date.

    Same company = same label (ticker without exchange prefix, e.g. NYSE:KO -> KO; else company
    name), case ignored. On a date both files quote, a tenor only one file has is filled from
    it. Where both have a number and they differ by more than MERGE_TOL_BP bp, the first file's
    number is kept and a note is returned. Companies stay in order of first appearance.

    Returns (merged curves, notes about disagreements).
    """
    merged: dict[str, CdsCurveFile] = {}
    notes = []
    for c in curves:
        key = c.label.upper()
        if key not in merged:
            merged[key] = c
            continue
        a = merged[key]
        rows = a.spreads.index.intersection(c.spreads.index)
        cols = a.spreads.columns.intersection(c.spreads.columns)
        diff = (a.spreads.loc[rows, cols] - c.spreads.loc[rows, cols]).abs()
        worst = diff.max().max() if diff.size else np.nan
        if np.isfinite(worst) and worst > MERGE_TOL_BP:
            bad = [d for d in cols if diff[d].max() > MERGE_TOL_BP]
            notes.append(f"{a.label}: {c.file_name} differs from {a.file_name} by up to "
                         f"{worst:,.3f} bp on {', '.join(f'{d:%Y-%m-%d}' for d in bad)}; "
                         f"kept {a.file_name}")
        spreads = a.spreads.combine_first(c.spreads).sort_index()
        spreads = spreads[sorted(spreads.columns)]
        contract = a.contract if _contract_family(a.contract or "") else c.contract or a.contract
        merged[key] = replace(a, spreads=spreads, entity=a.entity or c.entity,
                              ticker=a.ticker or c.ticker,
                              contract=contract,
                              quote_type=a.quote_type or c.quote_type,
                              source=a.source or c.source,
                              file_name=" + ".join(f for f in (a.file_name, c.file_name) if f))
    return list(merged.values()), notes


def unique_labels(curves: list[CdsCurveFile]) -> list[str]:
    """Chart labels for a list of curves, with ' (2)', ' (3)' added to repeats."""
    seen: dict[str, int] = {}
    out = []
    for c in curves:
        seen[c.label] = seen.get(c.label, 0) + 1
        out.append(c.label if seen[c.label] == 1 else f"{c.label} ({seen[c.label]})")
    return out


# ---------------------------------------------------------------- Treasury yields (FRED)
_DGS_RE = re.compile(r"^\s*DGS(\d+)\s*$", re.IGNORECASE)
RATE_MAX_GAP_DAYS = 7  # a quote date may use the last Treasury date up to this many days before


def parse_treasury(data, file_name: str = "") -> pd.DataFrame:
    """Read FRED Treasury yields: a 'Date' column plus DGS1, DGS3, ... columns.

        Date,DGS1,DGS3,DGS5,DGS7,DGS10
        2026-11-19,4.62,4.81,4.86,4.94,5.04

    Values stay as in the file: percent, bond-equivalent (semiannual) yields; convert with
    cds_model.cmt_to_continuous before using one as r. Returns a DataFrame indexed by date
    (oldest first) with one column per maturity in years (1.0, 3.0, ...).
    Raises ValueError if the Date or DGS columns are missing, or a date or value is unreadable.
    """
    text, file_name = _read_text(data, file_name)
    where = file_name or "Treasury file"
    table = pd.read_csv(io.StringIO(text), dtype=str).dropna(how="all")
    table.columns = [c.strip() for c in table.columns]
    if not table.columns.size or table.columns[0].lower() != "date":
        raise ValueError(f"{where}: first column must be 'Date'")
    tenors = {c: float(_DGS_RE.match(c).group(1)) for c in table.columns if _DGS_RE.match(c)}
    if not tenors:
        raise ValueError(f"{where}: no DGS columns (e.g. DGS5) in the header")
    try:
        vals = table[list(tenors)].apply(lambda s: pd.to_numeric(s.str.strip(), errors="raise"))
    except (ValueError, TypeError):
        raise ValueError(f"{where}: yields must be numbers (percent)") from None
    out = vals.rename(columns=tenors)
    out.index = _parse_dates(table["Date"], where)
    return out.sort_index()


def treasury_yield_on(table: pd.DataFrame, date, tenor: float = 5.0):
    """Yield (percent, as in the file) for `tenor` years on `date`, or None.

    Uses the last Treasury date on or before `date`, at most RATE_MAX_GAP_DAYS days earlier;
    None if there is no such date, the tenor is not in the table or the value is blank.
    """
    date = pd.Timestamp(date)
    if float(tenor) not in table.columns:
        return None
    earlier = table.index[table.index <= date]
    if not len(earlier) or (date - earlier[-1]).days > RATE_MAX_GAP_DAYS:
        return None
    v = table.loc[earlier[-1], float(tenor)]
    return None if pd.isna(v) else float(v)


# ---------------------------------------------------------------- team stale-quote flags
FLAG_COLUMNS = ["Ticker", "From", "To", "Reason", "Checked"]


def parse_quote_flags(data, file_name: str = "") -> pd.DataFrame:
    """Read the team's stale-quote flags (a team judgment, not Capital IQ data).

    Layout: Ticker,From,To,Reason,Checked; one row per flagged window; dates YYYY-MM-DD, both
    ends included. A window marks quote dates whose CDS quotes look like a held (stale) mark.
    Returns a DataFrame with those columns, From and To as Timestamps.
    Raises ValueError for a missing column, a blank ticker or reason, an unreadable date,
    From after To, or two overlapping windows for one ticker.
    """
    text, file_name = _read_text(data, file_name)
    where = file_name or "Flags file"
    table = pd.read_csv(io.StringIO(text), dtype=str).fillna("")
    table.columns = [c.strip() for c in table.columns]
    missing = [c for c in FLAG_COLUMNS if c not in table.columns]
    if missing:
        raise ValueError(f"{where}: missing column(s) {', '.join(missing)}")
    table = table[FLAG_COLUMNS].apply(lambda s: s.str.strip())
    if (table["Ticker"] == "").any() or (table["Reason"] == "").any():
        raise ValueError(f"{where}: every row needs a ticker and a reason")
    for col in ("From", "To"):
        try:
            table[col] = pd.to_datetime(table[col], format="%Y-%m-%d")
        except ValueError:
            raise ValueError(f"{where}: {col} dates must be YYYY-MM-DD") from None
    bad = table[table["From"] > table["To"]]
    if len(bad):
        raise ValueError(f"{where}: {bad['Ticker'].iloc[0]}: From is after To")
    for t, rows in table.sort_values("From").groupby("Ticker"):
        if (rows["From"].iloc[1:].to_numpy() <= rows["To"].iloc[:-1].to_numpy()).any():
            raise ValueError(f"{where}: {t}: flagged windows overlap")
    return table.reset_index(drop=True)


def quote_flag(flags: pd.DataFrame | None, ticker: str, date):
    """The flag row (a Series) whose window contains `date` for `ticker`, or None."""
    if flags is None or flags.empty:
        return None
    date = pd.Timestamp(date)
    hit = flags[(flags["Ticker"] == ticker) & (flags["From"] <= date) & (date <= flags["To"])]
    return None if hit.empty else hit.iloc[0]
