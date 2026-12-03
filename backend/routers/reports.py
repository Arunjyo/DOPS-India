from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional
from datetime import datetime, date
import io

from database import get_db
from models import (
    User, CaseSurveillance, Disease, Location,
    Prediction, Alert, AlertStatus, MLModel, EnvironmentalData
)
from auth import get_current_user

router = APIRouter()


# ── PDF helpers ────────────────────────────────────────────────────────────────
def _pdf_header(canvas, doc, title: str):
    from reportlab.lib import colors
    canvas.saveState()
    canvas.setFillColor(colors.HexColor("#1a3c5e"))
    canvas.rect(0, doc.pagesize[1] - 70, doc.pagesize[0], 70, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 16)
    canvas.drawString(40, doc.pagesize[1] - 40, "DOPS India — Disease Outbreak Prediction System")
    canvas.setFont("Helvetica", 11)
    canvas.drawString(40, doc.pagesize[1] - 58, title)
    canvas.setFillColor(colors.HexColor("#7f8c8d"))
    canvas.setFont("Helvetica", 9)
    canvas.drawRightString(doc.pagesize[0] - 40, 20, f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}  |  Page {doc.page}")
    canvas.restoreState()


def _build_pdf(title: str, elements: list) -> io.BytesIO:
    from reportlab.platypus import SimpleDocTemplate
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        topMargin=2.8 * cm, bottomMargin=1.5 * cm,
        leftMargin=1.5 * cm, rightMargin=1.5 * cm,
        title=title,
    )
    doc.build(elements, onFirstPage=lambda c, d: _pdf_header(c, d, title),
              onLaterPages=lambda c, d: _pdf_header(c, d, title))
    buf.seek(0)
    return buf


def _pdf_table(data: list, col_widths=None):
    from reportlab.platypus import Table, TableStyle
    from reportlab.lib import colors
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3c5e")),
        ("TEXTCOLOR",  (0, 0), (-1, 0), colors.white),
        ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, 0), 9),
        ("FONTSIZE",   (0, 1), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f7fa")]),
        ("GRID",       (0, 0), (-1, -1), 0.4, colors.HexColor("#dee2e6")),
        ("VALIGN",     (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _styles():
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    s = getSampleStyleSheet()
    s.add(ParagraphStyle("SectionTitle", parent=s["Heading2"],
                         textColor=colors.HexColor("#1a3c5e"), spaceAfter=6))
    s.add(ParagraphStyle("Meta", parent=s["Normal"],
                         textColor=colors.HexColor("#7f8c8d"), fontSize=9, spaceAfter=12))
    return s


# ── Excel helper ───────────────────────────────────────────────────────────────
def _excel_workbook(sheet_name: str, headers: list, rows: list) -> io.BytesIO:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name

    header_fill = PatternFill("solid", fgColor="1a3c5e")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    border = Border(
        left=Side(style="thin", color="DEE2E6"),
        right=Side(style="thin", color="DEE2E6"),
        top=Side(style="thin", color="DEE2E6"),
        bottom=Side(style="thin", color="DEE2E6"),
    )
    alt_fill = PatternFill("solid", fgColor="F5F7FA")

    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border

    for ri, row in enumerate(rows, 2):
        fill = alt_fill if ri % 2 == 0 else PatternFill()
        for ci, val in enumerate(row, 1):
            cell = ws.cell(row=ri, column=ci, value=val)
            cell.fill = fill
            cell.border = border
            cell.alignment = Alignment(vertical="center")

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _excel_response(buf: io.BytesIO, filename: str) -> StreamingResponse:
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


def _pdf_response(buf: io.BytesIO, filename: str) -> StreamingResponse:
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ── Report 1: Weekly Surveillance Summary ─────────────────────────────────────
@router.get("/weekly-surveillance")
def weekly_surveillance(
    format: str = Query("pdf", regex="^(pdf|excel)$"),
    disease_id: Optional[int] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (db.query(CaseSurveillance, Disease, Location)
         .join(Disease, CaseSurveillance.disease_id == Disease.id)
         .join(Location, CaseSurveillance.location_id == Location.id))
    if disease_id:
        q = q.filter(CaseSurveillance.disease_id == disease_id)
    if date_from:
        q = q.filter(CaseSurveillance.report_date >= date_from)
    if date_to:
        q = q.filter(CaseSurveillance.report_date <= date_to)
    records = q.order_by(CaseSurveillance.report_date.desc()).limit(500).all()

    headers = ["Date", "Disease", "State", "Cases", "Deaths", "Source"]
    rows = [
        (
            cs.report_date.strftime("%Y-%m-%d"),
            d.name, loc.state_name,
            cs.case_count, cs.death_count,
            cs.source or "—",
        )
        for cs, d, loc in records
    ]

    if format == "excel":
        return _excel_response(
            _excel_workbook("Weekly Surveillance", headers, rows),
            "weekly_surveillance.xlsx",
        )

    from reportlab.platypus import Paragraph, Spacer
    from reportlab.lib.units import cm
    s = _styles()
    elements = [
        Paragraph("Weekly Surveillance Summary", s["SectionTitle"]),
        Paragraph(f"Records: {len(rows)}  |  Period: {date_from or 'All'} → {date_to or 'All'}", s["Meta"]),
        Spacer(1, 0.3 * cm),
        _pdf_table([headers] + rows),
    ]
    return _pdf_response(_build_pdf("Weekly Surveillance Summary", elements), "weekly_surveillance.pdf")


# ── Report 2: Monthly Outbreak Risk ───────────────────────────────────────────
@router.get("/monthly-risk")
def monthly_risk(
    format: str = Query("pdf", regex="^(pdf|excel)$"),
    disease_id: Optional[int] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (db.query(Prediction, Disease, Location)
         .join(Disease, Prediction.disease_id == Disease.id)
         .join(Location, Prediction.location_id == Location.id))
    if disease_id:
        q = q.filter(Prediction.disease_id == disease_id)
    if date_from:
        q = q.filter(Prediction.target_date >= date_from)
    if date_to:
        q = q.filter(Prediction.target_date <= date_to)
    records = q.order_by(Prediction.outbreak_probability.desc()).limit(500).all()

    headers = ["State", "Disease", "Target Date", "Predicted Cases", "Outbreak Prob.", "Risk Level", "Horizon (wks)"]
    rows = []
    for pred, d, loc in records:
        prob = pred.outbreak_probability
        level = "CRITICAL" if prob >= 0.90 else "HIGH" if prob >= 0.75 else "MEDIUM" if prob >= 0.50 else "LOW"
        rows.append((
            loc.state_name, d.name,
            pred.target_date.strftime("%Y-%m-%d"),
            f"{pred.predicted_cases:.0f}",
            f"{prob:.1%}",
            level,
            pred.horizon_weeks,
        ))

    if format == "excel":
        return _excel_response(
            _excel_workbook("Monthly Risk", headers, rows),
            "monthly_outbreak_risk.xlsx",
        )

    from reportlab.platypus import Paragraph, Spacer
    from reportlab.lib.units import cm
    s = _styles()
    elements = [
        Paragraph("Monthly Outbreak Risk Report", s["SectionTitle"]),
        Paragraph(f"Total predictions: {len(rows)}", s["Meta"]),
        Spacer(1, 0.3 * cm),
        _pdf_table([headers] + rows),
    ]
    return _pdf_response(_build_pdf("Monthly Outbreak Risk Report", elements), "monthly_outbreak_risk.pdf")


# ── Report 3: Model Performance ───────────────────────────────────────────────
@router.get("/model-performance")
def model_performance(
    format: str = Query("pdf", regex="^(pdf|excel)$"),
    disease_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(MLModel, Disease).join(Disease, MLModel.disease_id == Disease.id)
    if disease_id:
        q = q.filter(MLModel.disease_id == disease_id)
    records = q.order_by(MLModel.created_at.desc()).all()

    headers = ["Model Name", "Type", "Disease", "RMSE", "MAE", "Accuracy", "F1 Score", "Production", "Created"]
    rows = []
    for m, d in records:
        metrics = m.metrics or {}
        rows.append((
            m.name, m.type.value, d.name,
            f"{metrics.get('rmse', 0):.4f}",
            f"{metrics.get('mae', 0):.4f}",
            f"{metrics.get('accuracy', 0):.2%}",
            f"{metrics.get('f1_score', 0):.4f}",
            "Yes" if m.is_production else "No",
            m.created_at.strftime("%Y-%m-%d"),
        ))

    if format == "excel":
        return _excel_response(
            _excel_workbook("Model Performance", headers, rows),
            "model_performance.xlsx",
        )

    from reportlab.platypus import Paragraph, Spacer
    from reportlab.lib.units import cm
    s = _styles()
    elements = [
        Paragraph("Model Performance Report", s["SectionTitle"]),
        Paragraph(f"Total models: {len(rows)}", s["Meta"]),
        Spacer(1, 0.3 * cm),
        _pdf_table([headers] + rows),
    ]
    return _pdf_response(_build_pdf("Model Performance Report", elements), "model_performance.pdf")


# ── Report 4: Alert Response Summary ─────────────────────────────────────────
@router.get("/alert-response")
def alert_response(
    format: str = Query("pdf", regex="^(pdf|excel)$"),
    disease_id: Optional[int] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (db.query(Alert, Disease, Location)
         .join(Disease, Alert.disease_id == Disease.id)
         .join(Location, Alert.location_id == Location.id))
    if disease_id:
        q = q.filter(Alert.disease_id == disease_id)
    if date_from:
        q = q.filter(Alert.sent_at >= date_from)
    if date_to:
        q = q.filter(Alert.sent_at <= date_to)
    records = q.order_by(Alert.sent_at.desc()).limit(500).all()

    total = len(records)
    acknowledged = sum(1 for a, _, __ in records if a.status == AlertStatus.acknowledged)
    resolved = sum(1 for a, _, __ in records if a.status == AlertStatus.resolved)

    headers = ["Date", "Disease", "State", "Level", "Status", "Acknowledged At", "Resolved At", "Response Time"]
    rows = []
    for alert, d, loc in records:
        resp_time = "—"
        if alert.acknowledged_at and alert.sent_at:
            delta = alert.acknowledged_at - alert.sent_at
            mins = int(delta.total_seconds() / 60)
            resp_time = f"{mins} min"
        rows.append((
            alert.sent_at.strftime("%Y-%m-%d %H:%M"),
            d.name, loc.state_name,
            alert.alert_level.value.upper(),
            alert.status.value,
            alert.acknowledged_at.strftime("%Y-%m-%d %H:%M") if alert.acknowledged_at else "—",
            alert.resolved_at.strftime("%Y-%m-%d %H:%M") if alert.resolved_at else "—",
            resp_time,
        ))

    if format == "excel":
        return _excel_response(
            _excel_workbook("Alert Response", headers, rows),
            "alert_response_summary.xlsx",
        )

    from reportlab.platypus import Paragraph, Spacer
    from reportlab.lib.units import cm
    s = _styles()
    elements = [
        Paragraph("Alert Response Summary", s["SectionTitle"]),
        Paragraph(
            f"Total: {total}  |  Acknowledged: {acknowledged}  |  Resolved: {resolved}  |  "
            f"Resolution Rate: {resolved / total:.1%}" if total else "No alerts found.",
            s["Meta"],
        ),
        Spacer(1, 0.3 * cm),
        _pdf_table([headers] + rows),
    ]
    return _pdf_response(_build_pdf("Alert Response Summary", elements), "alert_response_summary.pdf")


# ── Report 5: Environmental Correlation ───────────────────────────────────────
@router.get("/environmental-correlation")
def environmental_correlation(
    format: str = Query("pdf", regex="^(pdf|excel)$"),
    disease_id: Optional[int] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    env_q = db.query(EnvironmentalData, Location).join(Location, EnvironmentalData.location_id == Location.id)
    if date_from:
        env_q = env_q.filter(EnvironmentalData.measurement_date >= date_from)
    if date_to:
        env_q = env_q.filter(EnvironmentalData.measurement_date <= date_to)
    env_records = env_q.order_by(EnvironmentalData.measurement_date.desc()).limit(500).all()

    case_q = (db.query(CaseSurveillance, Disease, Location)
              .join(Disease, CaseSurveillance.disease_id == Disease.id)
              .join(Location, CaseSurveillance.location_id == Location.id))
    if disease_id:
        case_q = case_q.filter(CaseSurveillance.disease_id == disease_id)
    if date_from:
        case_q = case_q.filter(CaseSurveillance.report_date >= date_from)
    if date_to:
        case_q = case_q.filter(CaseSurveillance.report_date <= date_to)
    case_records = case_q.order_by(CaseSurveillance.report_date.desc()).limit(500).all()

    env_headers = ["Date", "State", "Temp (°C)", "Rainfall (mm)", "Humidity (%)", "Wind (km/h)"]
    env_rows = [
        (
            e.measurement_date.strftime("%Y-%m-%d"),
            loc.state_name,
            f"{e.temperature:.1f}" if e.temperature else "—",
            f"{e.rainfall:.1f}" if e.rainfall else "—",
            f"{e.humidity:.1f}" if e.humidity else "—",
            f"{e.wind_speed:.1f}" if e.wind_speed else "—",
        )
        for e, loc in env_records
    ]

    case_headers = ["Date", "Disease", "State", "Cases", "Deaths"]
    case_rows = [
        (cs.report_date.strftime("%Y-%m-%d"), d.name, loc.state_name, cs.case_count, cs.death_count)
        for cs, d, loc in case_records
    ]

    if format == "excel":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        wb = Workbook()

        def _fill_sheet(ws, headers, rows):
            hf = PatternFill("solid", fgColor="1a3c5e")
            hfont = Font(bold=True, color="FFFFFF", size=10)
            border = Border(
                left=Side(style="thin", color="DEE2E6"),
                right=Side(style="thin", color="DEE2E6"),
                top=Side(style="thin", color="DEE2E6"),
                bottom=Side(style="thin", color="DEE2E6"),
            )
            alt = PatternFill("solid", fgColor="F5F7FA")
            for ci, h in enumerate(headers, 1):
                c = ws.cell(row=1, column=ci, value=h)
                c.font = hfont; c.fill = hf
                c.alignment = Alignment(horizontal="center"); c.border = border
            for ri, row in enumerate(rows, 2):
                for ci, val in enumerate(row, 1):
                    c = ws.cell(row=ri, column=ci, value=val)
                    c.fill = alt if ri % 2 == 0 else PatternFill()
                    c.border = border
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(
                    max(len(str(c.value or "")) for c in col) + 4, 40)

        ws1 = wb.active
        ws1.title = "Environmental Data"
        _fill_sheet(ws1, env_headers, env_rows)
        ws2 = wb.create_sheet("Case Surveillance")
        _fill_sheet(ws2, case_headers, case_rows)

        buf = io.BytesIO()
        wb.save(buf); buf.seek(0)
        return _excel_response(buf, "environmental_correlation.xlsx")

    from reportlab.platypus import Paragraph, Spacer
    from reportlab.lib.units import cm
    s = _styles()
    elements = [
        Paragraph("Environmental Correlation Report", s["SectionTitle"]),
        Paragraph("Environmental Measurements", s["Meta"]),
        _pdf_table([env_headers] + env_rows),
        Spacer(1, 0.5 * cm),
        Paragraph("Case Surveillance Data", s["Meta"]),
        _pdf_table([case_headers] + case_rows),
    ]
    return _pdf_response(_build_pdf("Environmental Correlation Report", elements), "environmental_correlation.pdf")


# ── Report 6: Custom Date Range ───────────────────────────────────────────────
@router.get("/custom")
def custom_report(
    format: str = Query("pdf", regex="^(pdf|excel)$"),
    disease_id: Optional[int] = Query(None),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (db.query(CaseSurveillance, Disease, Location)
         .join(Disease, CaseSurveillance.disease_id == Disease.id)
         .join(Location, CaseSurveillance.location_id == Location.id))
    if disease_id:
        q = q.filter(CaseSurveillance.disease_id == disease_id)
    if date_from:
        q = q.filter(CaseSurveillance.report_date >= date_from)
    if date_to:
        q = q.filter(CaseSurveillance.report_date <= date_to)
    records = q.order_by(CaseSurveillance.report_date.desc()).limit(1000).all()

    headers = ["Date", "Disease", "State", "Cases", "Deaths", "Hospitalized", "Source"]
    rows = [
        (
            cs.report_date.strftime("%Y-%m-%d"),
            d.name, loc.state_name,
            cs.case_count, cs.death_count,
            cs.hospitalized_count or 0,
            cs.source or "—",
        )
        for cs, d, loc in records
    ]

    label = f"{date_from or 'All'} to {date_to or 'All'}"

    if format == "excel":
        return _excel_response(
            _excel_workbook("Custom Report", headers, rows),
            "custom_report.xlsx",
        )

    from reportlab.platypus import Paragraph, Spacer
    from reportlab.lib.units import cm
    s = _styles()
    elements = [
        Paragraph("Custom Date Range Report", s["SectionTitle"]),
        Paragraph(f"Period: {label}  |  Records: {len(rows)}", s["Meta"]),
        Spacer(1, 0.3 * cm),
        _pdf_table([headers] + rows),
    ]
    return _pdf_response(_build_pdf("Custom Date Range Report", elements), "custom_report.pdf")
