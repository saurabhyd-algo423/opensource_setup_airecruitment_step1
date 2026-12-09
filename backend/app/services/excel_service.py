import io
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Dict, Any, List, Optional
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter


UI_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _excel_event_datetime(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = (
            value
            if isinstance(value, datetime)
            else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        )
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UI_TIMEZONE)
        return parsed.astimezone(UI_TIMEZONE).replace(tzinfo=None)
    except (TypeError, ValueError, OverflowError):
        return None


class ExcelExportService:

    def __init__(self):
        # Color definitions
        self.header_fill = PatternFill(start_color="D9EAF7", end_color="D9EAF7", fill_type="solid")
        self.alternate_fill = PatternFill(start_color="F2F6FA", end_color="F2F6FA", fill_type="solid")
        self.jd_title_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
        self.border = Border(
            left=Side(style='thin', color='B4C6E7'),
            right=Side(style='thin', color='B4C6E7'),
            top=Side(style='thin', color='B4C6E7'),
            bottom=Side(style='thin', color='B4C6E7')
        )
        self.header_font = Font(bold=True, size=11)
        self.title_font = Font(bold=True, size=12)
        self.jd_title_font = Font(bold=True, size=13, color="FFFFFF")

        # Hiring recommendation fill colors
        self.strongly_recommended_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
        self.recommended_fill = PatternFill(start_color="DDEBF7", end_color="DDEBF7", fill_type="solid")
        self.moderate_fit_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
        self.not_recommended_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")

    def get_recommendation_fill(self, recommendation: str) -> Optional[PatternFill]:
        mapping = {
            "Strongly Recommended": self.strongly_recommended_fill,
            "Recommended": self.recommended_fill,
            "Moderate Fit": self.moderate_fit_fill,
            "Not Recommended": self.not_recommended_fill,
        }
        return mapping.get(recommendation)

    def create_state_sheet(
        self,
        workbook: Workbook,
        sheet_name: str,
        state: str,
        candidates: List[Dict[str, Any]],
        count: int,
        jd_title: str = "",
        is_completed: bool = False,
        date_fields: Optional[List[tuple[str, str, str]]] = None,
    ):
        sheet = workbook.create_sheet(title=sheet_name)
        date_fields = date_fields or []

        # Determine column count based on sheet type
        num_cols = 5 + len(date_fields) + (2 if is_completed else 0)
        last_col_letter = get_column_letter(num_cols)

        # ── Row 1: JD Title ──────────────────────────────────────────────
        jd_cell = sheet['A1']
        jd_cell.value = f"Job Description: {jd_title}" if jd_title else "Job Description"
        jd_cell.fill = self.jd_title_fill
        jd_cell.font = self.jd_title_font
        jd_cell.alignment = Alignment(horizontal='center', vertical='center')
        jd_cell.border = self.border
        sheet.merge_cells(f'A1:{last_col_letter}1')
        sheet.row_dimensions[1].height = 22

        # ── Row 2: State Header ──────────────────────────────────────────
        state_header = f"State: {state.capitalize()} (Count: {count})"
        state_cell = sheet['A2']
        state_cell.value = state_header
        state_cell.fill = self.header_fill
        state_cell.font = self.title_font
        state_cell.alignment = Alignment(horizontal='center', vertical='center')
        state_cell.border = self.border
        sheet.merge_cells(f'A2:{last_col_letter}2')
        sheet.row_dimensions[2].height = 18

        # ── Row 3: Column Headers ────────────────────────────────────────
        headers = ['ID', 'Name', 'Email', 'Phone', 'Location']
        headers.extend(label for label, _, _ in date_fields)
        if is_completed:
            headers.extend(['Evaluation Score', 'Hiring Recommendation'])

        for col_idx, header in enumerate(headers, start=1):
            cell = sheet.cell(row=3, column=col_idx)
            cell.value = header
            cell.fill = self.header_fill
            cell.font = self.header_font
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = self.border

        # ── Row 4+: Data ─────────────────────────────────────────────────
        if candidates:
            for row_idx, candidate in enumerate(candidates, start=4):
                row_fill = self.alternate_fill if (row_idx - 4) % 2 == 1 else None

                fields = [
                    candidate.get('id', ''),
                    candidate.get('name', ''),
                    candidate.get('email', '') or 'N/A',
                    candidate.get('phone', '') or 'N/A',
                    candidate.get('location', '') or 'N/A',
                ]
                fields.extend(
                    _excel_event_datetime(candidate.get(field)) or '—'
                    for _, field, _ in date_fields
                )

                if is_completed:
                    fields.append(candidate.get('evaluation_score', 'N/A'))
                    fields.append(candidate.get('hiring_recommendation', 'N/A'))

                for col_idx, value in enumerate(fields, start=1):
                    cell = sheet.cell(row=row_idx, column=col_idx)
                    cell.value = value
                    cell.border = self.border
                    is_date_column = 6 <= col_idx < 6 + len(date_fields)
                    cell.alignment = Alignment(
                        horizontal='center' if is_date_column else 'left',
                        vertical='center',
                    )
                    if is_date_column and isinstance(value, datetime):
                        cell.number_format = date_fields[col_idx - 6][2]
                    if row_fill:
                        cell.fill = row_fill

                # Apply hiring recommendation color to last two columns
                if is_completed:
                    recommendation = candidate.get('hiring_recommendation', '')
                    rec_fill = self.get_recommendation_fill(recommendation)
                    if rec_fill:
                        # Color both Evaluation Score and Hiring Recommendation cells
                        sheet.cell(row=row_idx, column=num_cols - 1).fill = rec_fill
                        sheet.cell(row=row_idx, column=num_cols).fill = rec_fill
        else:
            cell = sheet.cell(row=4, column=1)
            cell.value = "No candidates in this state"
            cell.fill = self.alternate_fill
            cell.border = self.border
            cell.alignment = Alignment(horizontal='center', vertical='center')
            sheet.merge_cells(f'A4:{last_col_letter}4')

        # ── Auto column widths ───────────────────────────────────────────
        for col_idx in range(1, num_cols + 1):
            column_letter = get_column_letter(col_idx)
            if 6 <= col_idx < 6 + len(date_fields):
                date_index = col_idx - 6
                is_interviewed = date_fields[date_index][0] == 'Interviewed'
                sheet.column_dimensions[column_letter].width = 22 if is_interviewed else 18
                continue
            max_length = 0
            for row_idx in range(1, sheet.max_row + 1):
                cell_value = sheet.cell(row=row_idx, column=col_idx).value
                if cell_value:
                    max_length = min(max(max_length, len(str(cell_value))), 50)
            adjusted_width = max(max_length + 2, 12)
            sheet.column_dimensions[column_letter].width = adjusted_width

        # Freeze from row 4 (below JD title, state header, column headers)
        sheet.freeze_panes = 'A4'

    def generate_jd_dashboard_excel(
        self,
        jd_id: str,
        jd_title: str,
        grouped_data: Dict[str, Any]
    ) -> io.BytesIO:

        workbook = Workbook()
        default_sheet = workbook.active
        workbook.remove(default_sheet)

        state_mappings = [
            ('screening', 'Screening', False, [('Resume Uploaded', 'resume_uploaded_at', 'DD MMM YYYY')]),
            ('scheduled', 'Scheduled', False, [
                ('Resume Uploaded', 'resume_uploaded_at', 'DD MMM YYYY'),
                ('Interview Scheduled', 'interview_scheduled_at', 'DD MMM YYYY'),
            ]),
            ('completed', 'Completed', True, [
                ('Resume Uploaded', 'resume_uploaded_at', 'DD MMM YYYY'),
                ('Interview Scheduled', 'interview_scheduled_at', 'DD MMM YYYY'),
                ('Interviewed', 'interview_taken_at', 'DD MMM YYYY HH:MM'),
            ]),
        ]

        for state_key, sheet_name, is_completed, date_fields in state_mappings:
            candidates = grouped_data.get(state_key, [])
            count = len(candidates)
            self.create_state_sheet(
                workbook=workbook,
                sheet_name=sheet_name,
                state=state_key,
                candidates=candidates,
                count=count,
                jd_title=jd_title,
                is_completed=is_completed,
                date_fields=date_fields,
            )

        excel_file = io.BytesIO()
        workbook.save(excel_file)
        excel_file.seek(0)

        return excel_file


excel_export_service = ExcelExportService()
