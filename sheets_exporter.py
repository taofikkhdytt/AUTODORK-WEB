import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import json
import os

# Konfigurasi
CREDENTIALS_FILE = "credentials.json"
SPREADSHEET_ID = "1qrSxv5BqwSIuqVpw6mGLF6new4tbnwj4bOnSjMo8QlE"

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]

# Header untuk sheet DATA
DATA_HEADERS = [
    "No", "Tanggal", "Link Website", "INSTANSI",
    "Tipe Insiden", "Severity", "Score", "Solved Date", "Keterangan"
]

# Header untuk sheet REKAP
REKAP_HEADERS = [
    "No", "Domain", "INSTANSI", "Tanggal Scan",
    "Total Temuan", "Critical", "High", "Medium", "Low", "Status"
]

def get_client():
    """Buat koneksi ke Google Sheets"""
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=SCOPES)
    return gspread.authorize(creds)

def init_headers(sheet, headers):
    """Inisialisasi header jika sheet masih kosong"""
    try:
        first_row = sheet.row_values(1)
        if not first_row:
            sheet.append_row(headers)
            # Format header (bold tidak bisa via gspread basic, tapi bisa format warna)
            sheet.format("1:1", {
                "backgroundColor": {"red": 0.11, "green": 0.31, "blue": 0.85},
                "textFormat": {"bold": True, "foregroundColor": {"red": 1, "green": 1, "blue": 1}},
                "horizontalAlignment": "CENTER"
            })
    except Exception as e:
        print(f"[sheets] Warning init headers: {e}")

def get_category_label(findings):
    """Ambil kategori tipe insiden dari findings"""
    if not findings:
        return "Web Defacement"
    categories = set(f.get("category", "") for f in findings)
    if "judi" in categories:
        return "Web Defacement - Judi Online"
    if "phishing" in categories:
        return "Phishing"
    if "malware" in categories:
        return "Malware"
    return "Web Defacement"

def get_keterangan(severity):
    """Map severity ke keterangan"""
    mapping = {
        "CRITICAL": "Terserang",
        "HIGH": "Terserang",
        "MEDIUM": "Suspend",
        "LOW": "Suspend",
        "INFO": "Monitoring"
    }
    return mapping.get(severity, "Monitoring")

def get_next_no(sheet):
    """Ambil nomor urut berikutnya"""
    try:
        all_values = sheet.get_all_values()
        # Hitung baris data (exclude header)
        data_rows = [r for r in all_values[1:] if any(r)]
        return len(data_rows) + 1
    except:
        return 1

def export_to_sheets(domain, results, scan_record):
    """
    Push hasil scan ke Google Sheets.
    - Sheet DATA: satu baris per URL temuan
    - Sheet REKAP: satu baris per domain scan
    """
    from instansi_resolver import resolve_instansi

    # Extract semua data dari scan_record SEKARANG (sebelum session expired)
    try:
        started_at = started_at
        total_findings = total_findings
        critical = critical
        high = high
        medium = medium
        low = low
    except Exception:
        from datetime import datetime
        started_at = datetime.now()
        total_findings = len(results)
        critical = sum(1 for r in results if r.get("severity") == "CRITICAL")
        high = sum(1 for r in results if r.get("severity") == "HIGH")
        medium = sum(1 for r in results if r.get("severity") == "MEDIUM")
        low = sum(1 for r in results if r.get("severity") == "LOW")

    try:
        print(f"[sheets] Menghubungkan ke Google Sheets...")
        client = get_client()
        spreadsheet = client.open_by_key(SPREADSHEET_ID)

        # Ambil sheet DATA dan REKAP
        try:
            data_sheet = spreadsheet.worksheet("DATA")
        except gspread.WorksheetNotFound:
            data_sheet = spreadsheet.add_worksheet(title="DATA", rows=1000, cols=20)

        try:
            rekap_sheet = spreadsheet.worksheet("REKAP")
        except gspread.WorksheetNotFound:
            rekap_sheet = spreadsheet.add_worksheet(title="REKAP", rows=500, cols=15)

        # Init headers kalau belum ada
        init_headers(data_sheet, DATA_HEADERS)
        init_headers(rekap_sheet, REKAP_HEADERS)

        # Resolve nama instansi
        print(f"[sheets] Resolving instansi untuk {domain}...")
        instansi = resolve_instansi(domain)

        # Tanggal scan
        tanggal = started_at.strftime("%d/%m/%Y") if started_at else datetime.now().strftime("%d/%m/%Y")

        # ===== SHEET DATA =====
        print(f"[sheets] Menulis {len(results)} temuan ke sheet DATA...")
        no = get_next_no(data_sheet)
        rows_to_add = []

        for result in results:
            severity = result.get("severity", "INFO")
            findings = result.get("findings", [])
            tipe_insiden = get_category_label(findings)
            keterangan = get_keterangan(severity)

            row = [
                no,
                tanggal,
                result.get("url", ""),
                instansi,
                tipe_insiden,
                severity,
                result.get("score", 0),
                "",  # Solved Date (diisi manual)
                keterangan
            ]
            rows_to_add.append(row)
            no += 1

        # Batch insert untuk efisiensi
        if rows_to_add:
            data_sheet.append_rows(rows_to_add, value_input_option="USER_ENTERED")

        # ===== SHEET REKAP =====
        print(f"[sheets] Update sheet REKAP...")
        rekap_no = get_next_no(rekap_sheet)
        rekap_row = [
            rekap_no,
            domain,
            instansi,
            tanggal,
            total_findings,
            critical,
            high,
            medium,
            low,
            "Selesai"
        ]
        rekap_sheet.append_row(rekap_row, value_input_option="USER_ENTERED")

        print(f"[sheets] ✅ Export selesai! {len(rows_to_add)} baris ditambahkan ke DATA, 1 baris ke REKAP")
        return True

    except Exception as e:
        import traceback
        print(f"[sheets] ❌ Error export: {e}")
        traceback.print_exc()
        return False


if __name__ == "__main__":
    # Test koneksi
    try:
        client = get_client()
        spreadsheet = client.open_by_key(SPREADSHEET_ID)
        print(f"✅ Koneksi berhasil! Spreadsheet: {spreadsheet.title}")
    except Exception as e:
        print(f"❌ Koneksi gagal: {e}")
