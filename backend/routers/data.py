from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Optional
import pandas as pd
import io
import math
import random

from config import DISEASES_CONFIG
from database import get_db
from models import User, DataUpload, CaseSurveillance, EnvironmentalData, Location, Disease
from auth import require_epidemiologist, get_current_user
from schemas import DataQualityResponse, ValidationResponse

router = APIRouter()

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}

INDIA_STATE_CODES = [
    "AN", "AP", "AR", "AS", "BR", "CH", "CT", "DH", "DL",
    "GA", "GJ", "HP", "HR", "JH", "JK", "KA", "KL", "LA",
    "LD", "MH", "ML", "MN", "MP", "MZ", "NL", "OD", "PB",
    "PY", "RJ", "SK", "TG", "TN", "TR", "UP", "UT", "WB",
]
INDIA_STATE_SET = set(INDIA_STATE_CODES)

REQUIRED_UPLOAD_COLS = {
    "report_date",
    "state_code",
    "case_count",
    "death_count",
    "avg_temp",
    "rainfall_mm",
    "humidity",
}
OPTIONAL_UPLOAD_COLS = {"hospitalized_count", "source"}


def _read_upload(file: UploadFile) -> pd.DataFrame:
    content = file.file.read()
    ext = "." + file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")
    if ext == ".csv":
        df = pd.read_csv(io.BytesIO(content))
    else:
        xl = pd.ExcelFile(io.BytesIO(content))
        sheet = "Data" if "Data" in xl.sheet_names else xl.sheet_names[0]
        df = xl.parse(sheet)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    if "state_code" in df.columns:
        df["state_code"] = df["state_code"].astype(str).str.strip().str.upper()
    return df


def _validate_df(df: pd.DataFrame) -> dict:
    missing = REQUIRED_UPLOAD_COLS - set(df.columns)
    errors, warnings = [], []
    if missing:
        errors.append(
            f"Missing required columns: {sorted(missing)}. Found columns: {list(df.columns)}"
        )

    invalid_states = set()
    if "state_code" in df.columns:
        invalid_states = {
            s for s in df["state_code"].dropna().unique() if s not in INDIA_STATE_SET
        }
        if invalid_states:
            errors.append(
                f"Invalid Indian ISO 3166-2:IN state_code(s): {sorted(invalid_states)}"
            )

    present_required = [c for c in REQUIRED_UPLOAD_COLS if c in df.columns]
    for col in present_required:
        cnt = int(df[col].isnull().sum())
        if cnt > 0:
            warnings.append(f"Required column '{col}' has {cnt} null values")

    if missing:
        rows_invalid = len(df)
    else:
        bad_null = df[present_required].isnull().any(axis=1)
        bad_state = ~df["state_code"].isin(INDIA_STATE_SET)
        rows_invalid = int((bad_null | bad_state).sum())
    return {
        "valid": len(errors) == 0,
        "rows_valid": len(df) - rows_invalid,
        "rows_invalid": rows_invalid,
        "errors": errors,
        "warnings": warnings,
    }


@router.post("/upload")
async def upload_data(
    file: UploadFile = File(...),
    disease_id: int = Form(...),
    current_user: User = Depends(require_epidemiologist),
    db: Session = Depends(get_db),
):
    df = _read_upload(file)
    validation = _validate_df(df)

    upload = DataUpload(
        filename=file.filename,
        file_type=file.filename.rsplit(".", 1)[-1].lower(),
        disease_id=disease_id,
        rows_processed=validation["rows_valid"],
        rows_failed=validation["rows_invalid"],
        status="completed" if validation["valid"] else "failed",
        validation_report=validation,
        uploaded_by=current_user.id,
    )
    db.add(upload)

    if validation["valid"]:
        loc_map = {
            loc.state_code.upper(): loc.id for loc in db.query(Location).all()
        }
        for _, row in df.iterrows():
            code = str(row.get("state_code", "")).strip().upper()
            loc_id = loc_map.get(code)
            if not loc_id:
                continue
            dt = pd.to_datetime(row["report_date"]).to_pydatetime()
            hosp_val = row.get("hospitalized_count", 0)
            hosp_count = 0 if pd.isna(hosp_val) else int(hosp_val)
            src_val = row.get("source", "IDSP")
            src = "IDSP" if pd.isna(src_val) or not str(src_val).strip() else str(src_val).strip()

            db.add(
                CaseSurveillance(
                    disease_id=disease_id,
                    location_id=loc_id,
                    report_date=dt,
                    case_count=int(row["case_count"]),
                    death_count=int(row["death_count"]),
                    hospitalized_count=hosp_count,
                    source=src,
                )
            )
            db.add(
                EnvironmentalData(
                    location_id=loc_id,
                    measurement_date=dt,
                    temperature=float(row["avg_temp"]),
                    rainfall=float(row["rainfall_mm"]),
                    humidity=float(row["humidity"]),
                )
            )
    db.commit()
    return {"upload_id": upload.id, "validation": validation, "status": upload.status}


@router.post("/validate", response_model=ValidationResponse)
async def validate_file(
    file: UploadFile = File(...),
    current_user: User = Depends(require_epidemiologist),
):
    df = _read_upload(file)
    result = _validate_df(df)
    return ValidationResponse(**result)


@router.get("/sources")
def get_data_sources(current_user: User = Depends(get_current_user)):
    return {
        "sources": [
            {
                "id": 1,
                "name": "IMD / OpenWeatherMap India",
                "type": "weather",
                "status": "active",
                "last_sync": "2026-12-01T10:00:00Z",
            },
            {
                "id": 2,
                "name": "IDSP / NCDC India",
                "type": "surveillance",
                "status": "active",
                "last_sync": "2026-12-01T08:00:00Z",
            },
            {
                "id": 3,
                "name": "Hospital Sentinel Network",
                "type": "clinical",
                "status": "simulated",
                "last_sync": "2026-12-01T09:30:00Z",
            },
        ]
    }


@router.get("/quality-metrics", response_model=DataQualityResponse)
def get_quality_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total = db.query(CaseSurveillance).count()
    return DataQualityResponse(
        completeness=round(min(1.0, total / max(1, 500)), 3),
        accuracy=0.95,
        timeliness=0.90,
        total_records=total,
        issues=[] if total > 0 else ["No surveillance data uploaded yet"],
    )


@router.get("/uploads")
def list_uploads(
    current_user: User = Depends(require_epidemiologist),
    db: Session = Depends(get_db),
):
    uploads = db.query(DataUpload).order_by(DataUpload.created_at.desc()).limit(50).all()
    return [
        {
            "id": u.id,
            "filename": u.filename,
            "status": u.status,
            "rows_processed": u.rows_processed,
            "created_at": u.created_at,
        }
        for u in uploads
    ]


@router.get("/diseases")
def list_diseases(db: Session = Depends(get_db)):
    """Return central disease list synced with DB IDs."""
    db_diseases = {d.name.lower(): d.id for d in db.query(Disease).all()}
    return [
        {
            "id": db_diseases.get(d["name"].lower(), d["id"]),
            "slug": d["slug"],
            "name": d["name"],
            "transmission_type": d["transmission_type"],
            "incubation_days": d["incubation_days"],
            "color": d["color"],
        }
        for d in DISEASES_CONFIG
    ]


@router.get("/sample-template")
def download_sample_template(
    disease: str = Query("malaria"),
    format: str = Query("excel", regex="^(excel|csv)$"),
    current_user: User = Depends(get_current_user),
):
    """Download a sample Indian surveillance + weather template pre-filled with realistic weekly data."""
    disease_key = disease.strip().lower()
    by_slug = {d["slug"]: d for d in DISEASES_CONFIG}
    if disease_key not in by_slug:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported disease '{disease}'. Valid options: {sorted(by_slug.keys())}",
        )
    disease_cfg = by_slug[disease_key]
    p = disease_cfg["template_profile"]
    random.seed(42 + disease_cfg["id"])

    rows = []
    # 52 weeks across all 36 Indian states & UTs
    for week in range(52):
        dt = pd.Timestamp("2025-01-06") + pd.Timedelta(weeks=week)
        date_str = dt.strftime("%Y-%m-%d")
        week_num = dt.isocalendar().week
        monsoon = max(0.0, math.sin((week_num - 18) * math.pi / 22.0))

        for idx, state in enumerate(INDIA_STATE_CODES):
            base_temp = 24.5 + 6.5 * math.cos((week_num - 20) * math.pi / 26.0) + (idx % 5) * 0.6
            avg_temp = round(base_temp + random.uniform(-1.5, 1.5), 1)
            rainfall_mm = round(max(0.0, 10.0 + 210.0 * monsoon + random.uniform(-10.0, 40.0)), 1)
            humidity = round(min(98.0, max(30.0, 48.0 + 35.0 * monsoon + random.uniform(-5.0, 8.0))), 1)

            base = random.randint(*p["base"])
            seasonal = int(base * 0.45 * monsoon)
            cases = max(0, base + seasonal + random.randint(-8, 8))
            deaths = max(0, round(cases * p["death_rate"] + random.uniform(-0.3, 0.4)))
            hosp = max(0, round(cases * p["hosp_rate"] + random.uniform(-1, 1)))
            rows.append(
                {
                    "report_date": date_str,
                    "state_code": state,
                    "case_count": cases,
                    "death_count": deaths,
                    "avg_temp": avg_temp,
                    "rainfall_mm": rainfall_mm,
                    "humidity": humidity,
                    "hospitalized_count": hosp,
                    "source": "IDSP",
                }
            )

    df = pd.DataFrame(rows)

    if format == "csv":
        buf = io.BytesIO(df.to_csv(index=False).encode())
        return StreamingResponse(
            buf,
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=sample_{disease_key}_india_data.csv"
            },
        )

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    wb = Workbook()

    ws_info = wb.active
    ws_info.title = "Instructions"
    ws_info.column_dimensions["A"].width = 24
    ws_info.column_dimensions["B"].width = 68

    title_font = Font(bold=True, size=13, color="FFFFFF")
    title_fill = PatternFill("solid", fgColor="1a3c5e")
    header_font = Font(bold=True, size=11, color="1a3c5e")
    normal_font = Font(size=10)

    ws_info.merge_cells("A1:B1")
    ws_info["A1"] = f"DOPS India — {disease_cfg['name']} Surveillance & Weather Template"
    ws_info["A1"].font = title_font
    ws_info["A1"].fill = title_fill
    ws_info["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws_info.row_dimensions[1].height = 30

    instructions = [
        ("Column", "Description"),
        ("report_date", "Weekly report date in YYYY-MM-DD format (required, e.g. 2025-01-06)"),
        ("state_code", "2-letter Indian ISO 3166-2:IN state/UT code (required, e.g. MH, KA, TN, DL)"),
        ("case_count", "Number of confirmed cases (required, integer)"),
        ("death_count", "Number of deaths (required, integer, 0 if none)"),
        ("avg_temp", "Weekly average temperature in °C (required, float)"),
        ("rainfall_mm", "Weekly rainfall in mm (required, float)"),
        ("humidity", "Weekly average relative humidity in % (required, float)"),
        ("hospitalized_count", "Number hospitalized (optional, integer)"),
        ("source", "Data source name (optional, e.g. IDSP, State Health Dept, WHO India)"),
    ]
    for ri, (col, desc) in enumerate(instructions, 2):
        c1 = ws_info.cell(row=ri, column=1, value=col)
        c2 = ws_info.cell(row=ri, column=2, value=desc)
        if ri == 2:
            c1.font = header_font
            c2.font = header_font
        else:
            c1.font = Font(bold=True, size=10)
            c2.font = normal_font
        if ri % 2 == 0:
            for c in (c1, c2):
                c.fill = PatternFill("solid", fgColor="F5F7FA")

    ws_info.merge_cells("A13:B13")
    ws_info["A13"] = "Valid Indian State & UT Codes (ISO 3166-2:IN):"
    ws_info["A13"].font = Font(bold=True, size=10, color="1a3c5e")
    ws_info.merge_cells("A14:B14")
    ws_info["A14"] = ", ".join(INDIA_STATE_CODES)
    ws_info["A14"].font = Font(size=9, color="555555")
    ws_info["A14"].alignment = Alignment(wrap_text=True)
    ws_info.row_dimensions[14].height = 36

    ws_data = wb.create_sheet("Data")
    headers = list(df.columns)
    hdr_fill = PatternFill("solid", fgColor="1a3c5e")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    alt_fill = PatternFill("solid", fgColor="F5F7FA")
    border = Border(
        left=Side(style="thin", color="DEE2E6"),
        right=Side(style="thin", color="DEE2E6"),
        top=Side(style="thin", color="DEE2E6"),
        bottom=Side(style="thin", color="DEE2E6"),
    )

    for ci, h in enumerate(headers, 1):
        cell = ws_data.cell(row=1, column=ci, value=h)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center")
        cell.border = border

    for ri, row in enumerate(df.itertuples(index=False), 2):
        for ci, val in enumerate(row, 1):
            cell = ws_data.cell(row=ri, column=ci, value=val)
            cell.fill = alt_fill if ri % 2 == 0 else PatternFill()
            cell.border = border
            cell.alignment = Alignment(vertical="center")

    for col in ws_data.columns:
        ws_data.column_dimensions[col[0].column_letter].width = min(
            max(len(str(c.value or "")) for c in col) + 4, 30
        )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename=sample_{disease_key}_india_data.xlsx"
        },
    )
