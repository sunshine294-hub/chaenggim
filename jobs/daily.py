"""매일 00:10(한국 시간) 작업: 기한이 지난 미납 항목을 '기한 지남'으로 바꾸고 결과를 로그에 남긴다.

systemd 타이머: deploy/chaenggim-daily.timer (매일 00:10 Asia/Seoul, Amazon Linux 2023에는 cron이 없다)

"""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from notice_server import connect, refresh_overdue  # noqa: E402

if __name__ == "__main__":
    n = refresh_overdue(connect())
    print(f"{dt.datetime.now().isoformat(timespec='seconds')} overdue_updated={n}")
