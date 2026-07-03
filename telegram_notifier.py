import requests
import json
import os
from datetime import datetime


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str):
        self.token = token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{token}"

    def send_message(self, text: str, parse_mode: str = "HTML"):
        url = f"{self.base_url}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": True
        }
        try:
            resp = requests.post(url, json=payload, timeout=10)
            return resp.json()
        except Exception as e:
            print(f"[ERROR] Telegram send_message: {e}")
            return None

    def send_document(self, file_path: str, caption: str = ""):
        url = f"{self.base_url}/sendDocument"
        try:
            with open(file_path, 'rb') as f:
                files = {'document': f}
                data = {
                    "chat_id": self.chat_id,
                    "caption": caption,
                    "parse_mode": "HTML"
                }
                resp = requests.post(url, files=files, data=data, timeout=30)
                return resp.json()
        except Exception as e:
            print(f"[ERROR] Telegram send_document: {e}")
            return None

    def _get_severity_emoji(self, score: int) -> tuple:
        """Return (emoji, label) berdasarkan score"""
        if score >= 100:
            return "🔴", "CRITICAL"
        elif score >= 60:
            return "🟠", "HIGH"
        elif score >= 30:
            return "🟡", "MEDIUM"
        else:
            return "🟢", "LOW"

    def _get_baseline_text(self, baseline: str) -> str:
        if str(baseline).upper() == "CHANGED":
            return "⚠️ Baseline: CHANGED"
        elif str(baseline).upper() == "UNCHANGED":
            return "✅ Baseline: UNCHANGED"
        else:
            return f"⚫ Baseline: {baseline}"

    def _format_domain_tag(self, domain: str) -> str:
        """Ubah domain jadi hashtag, misal jatengprov.go.id → #jatengprov_go_id"""
        tag = domain.replace(".", "_").replace("-", "_").replace("/", "")
        return f"#autodork #{tag}"

    def send_alert(self, url: str, score: int, baseline: str, keywords: list, domain: str = ""):
        """
        Kirim satu alert dengan format persis seperti screenshot.
        
        Args:
            url      : URL yang ditemukan
            score    : Skor temuan (int)
            baseline : 'CHANGED' / 'UNCHANGED'
            keywords : List keyword yang cocok, misal ['judol', '4d', '3d']
            domain   : Domain asal, untuk hashtag
        """
        emoji, label = self._get_severity_emoji(score)
        baseline_text = self._get_baseline_text(baseline)
        keyword_str = ", ".join(keywords) if keywords else "-"

        # Ekstrak domain dari URL kalau tidak di-pass
        if not domain:
            try:
                from urllib.parse import urlparse
                domain = urlparse(url).netloc
            except:
                domain = "unknown"

        hashtags = self._format_domain_tag(domain)

        msg = (
            f"{emoji} <b>AUTODORK ALERT — {label}</b>\n"
            f"{'─' * 32}\n"
            f"🌐 URL: {url}\n"
            f"📊 Score: {score}\n"
            f"{baseline_text}\n"
            f"⚫ Keyword: {keyword_str}\n"
            f"\n"
            f"{hashtags}"
        )

        result = self.send_message(msg)
        if result and result.get("ok"):
            print(f"[✓] Alert terkirim: {url} | Score: {score} | {label}")
        else:
            print(f"[✗] Gagal kirim alert: {url}")
        return result

    def send_summary(self, domain: str, results: list):
        """
        Kirim ringkasan setelah semua alert dikirim.
        Format: AUTODORK — Ringkasan Scan (seperti preview di sidebar screenshot)
        
        Args:
            domain  : Domain yang discan
            results : List dict hasil scan, masing-masing berisi url, score, baseline, keywords
        """
        timestamp = datetime.now().strftime("%d/%m/%Y %H:%M")
        total = len(results)

        critical = sum(1 for r in results if r.get("score", 0) >= 100)
        high     = sum(1 for r in results if 60 <= r.get("score", 0) < 100)
        medium   = sum(1 for r in results if 30 <= r.get("score", 0) < 60)
        low      = sum(1 for r in results if r.get("score", 0) < 30)

        changed   = sum(1 for r in results if str(r.get("baseline", "")).upper() == "CHANGED")
        unchanged = sum(1 for r in results if str(r.get("baseline", "")).upper() == "UNCHANGED")

        msg = (
            f"📋 <b>AUTODORK — Ringkasan Scan</b>\n"
            f"{'─' * 32}\n"
            f"🌐 Domain : <code>{domain}</code>\n"
            f"📅 Waktu  : {timestamp}\n"
            f"{'─' * 32}\n"
            f"📊 <b>Temuan ({total} total):</b>\n"
            f"  🔴 Critical : {critical}\n"
            f"  🟠 High     : {high}\n"
            f"  🟡 Medium   : {medium}\n"
            f"  🟢 Low      : {low}\n"
            f"{'─' * 32}\n"
            f"🔄 <b>Baseline:</b>\n"
            f"  ⚠️ Changed   : {changed}\n"
            f"  ✅ Unchanged : {unchanged}\n"
            f"\n"
            f"#autodork #summary"
        )

        result = self.send_message(msg)
        if result and result.get("ok"):
            print(f"[✓] Ringkasan terkirim untuk domain: {domain}")
        else:
            print(f"[✗] Gagal kirim ringkasan")
        return result

    def send_report_file(self, file_path: str, domain: str = ""):
        """Kirim file JSON/TXT laporan sebagai attachment"""
        caption = f"📎 <b>Laporan AUTODORK</b>\n🌐 {domain}\n📅 {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        result = self.send_document(file_path, caption)
        if result and result.get("ok"):
            print(f"[✓] File laporan terkirim: {file_path}")
        else:
            print(f"[✗] Gagal kirim file: {file_path}")
        return result

    def process_result_json(self, json_path: str, send_file: bool = True):
        """
        Load file result_*.json dari AUTODORK dan kirim semua alert + ringkasan.
        
        Sesuaikan key di sini dengan struktur JSON hasil scan Anda.
        """
        print(f"\n[*] Memproses: {json_path}")

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # === SESUAIKAN KEY INI DENGAN STRUKTUR JSON ANDA ===
        domain   = data.get("domain", os.path.basename(json_path))
        findings = data.get("findings", data.get("results", []))
        # ====================================================

        if not findings:
            print(f"[!] Tidak ada temuan di {json_path}")
            return

        # Kirim tiap alert satu per satu
        for item in findings:
            self.send_alert(
                url      = item.get("url", "-"),
                score    = item.get("score", 0),
                baseline = item.get("baseline", "UNKNOWN"),
                keywords = item.get("keywords", []),
                domain   = domain
            )

        # Kirim ringkasan
        self.send_summary(domain, findings)

        # Kirim file laporan sebagai attachment
        if send_file:
            self.send_report_file(json_path, domain)


# ─────────────────────────────────────────────
# CONTOH PEMAKAIAN LANGSUNG
# ─────────────────────────────────────────────
if __name__ == "__main__":
    BOT_TOKEN = "ISI_TOKEN_BOT_ANDA"
    CHAT_ID   = "ISI_CHAT_ID_ANDA"   # bisa user ID atau group/channel ID

    notif = TelegramNotifier(BOT_TOKEN, CHAT_ID)

    # Opsi 1: Kirim dari file JSON hasil scan
    import glob
    for result_file in glob.glob("result_*.json"):
        notif.process_result_json(result_file, send_file=True)

    # Opsi 2: Kirim alert manual (untuk integrasi langsung di kode scan)
    # notif.send_alert(
    #     url      = "https://setda.jatengprov.go.id/",
    #     score    = 144,
    #     baseline = "UNCHANGED",
    #     keywords = ["judol", "4d", "3d"],
    #     domain   = "jatengprov.go.id"
    # )
