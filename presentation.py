"""챙김의 첫 화면과 기한 요약. 문서 원문이 들어가는 값은 HTML로 해석하지 않는다."""
from __future__ import annotations

import datetime as dt
from base64 import b64encode
from html import escape

SLOGAN = "누군가에게 부탁하지 않아도, 내 삶의 일을 스스로 챙길 수 있도록."

# 봉투 밖으로 보이는 확인 표시를 같은 형태로 두 크기에서 쓴다.
LOGO = """<svg viewBox="0 0 92 82" aria-hidden="true" focusable="false">
<path fill="#0c493e" d="M6 34Q6 30 14 25L41 7Q46 4 51 7L80 26Q86 30 86 35V69Q86 76 78 76H14Q6 76 6 68Z"/>
<g transform="rotate(-7 45 37)">
<rect x="19" y="11" width="54" height="52" rx="6" fill="#ffefc8" stroke="#0c493e" stroke-width="2.5"/>
<path d="m34 31 8 8 17-17" stroke="#116252" fill="none" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
</g>
<path fill="#399981" d="M6 32 44 53 86 32V69Q86 76 79 76H14Q6 76 6 68Z"/>
<path fill="#126153" d="M7 72 40 49Q46 45 52 49L85 72Q84 76 78 76H14Q8 76 7 72Z"/>
<path d="m75 12 4-7m2 14 8-3" stroke="#da762e" stroke-width="4.5" stroke-linecap="round"/>
</svg>"""
LOGO_IMAGE = "data:image/svg+xml;base64," + b64encode(
    LOGO.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ').encode()
).decode("ascii")

STYLE = """<style>
.stApp {background:#fcfbf7}
.stMainBlockContainer {max-width:38rem; padding:2.2rem 1.2rem 3rem}
.stApp header[data-testid="stHeader"] {background:transparent; height:0}
.stMain {--ink:#163932;--green:#126153;--line:#c9d8d1;color:var(--ink)}
.stMain p, .stMain summary, .stMain h1, .stMain h2, .stMain h3 {
  word-break:keep-all; overflow-wrap:anywhere; line-height:1.55;letter-spacing:-.025em}
.stMain h3 {font-size:1.4rem;line-height:1.35;padding:0}
.stMain [data-testid="stCaptionContainer"] {opacity:1;color:#425d55}
.stMain [data-testid="stCaptionContainer"] p {color:#425d55; font-size:.94rem}
.stMain button, .stMain [data-testid="stCheckbox"] label {min-height:2.9rem}
.stMain button p, .stMain [data-testid="stCheckbox"] p {font-size:1.06rem}
.stMain button {border-radius:15px}
.stMain button:focus-visible, .stMain summary:focus-visible {outline:3px solid #b55711;outline-offset:3px}
.stMain [data-testid="stExpander"] details {border:1px solid var(--line);border-radius:15px;background:white}
.stMain [data-testid="stExpander"] details>summary {min-height:3.4rem;padding:.65rem .9rem;color:var(--ink)}
.stMain [data-testid="stExpander"] details>summary:has([data-testid="stExpanderIcon"])::after {
  content:"";display:block;width:.47rem;height:.47rem;flex:none;
  margin:0 .3rem .18rem auto;border:solid #486b60;border-width:0 2px 2px 0;transform:rotate(45deg)}
.stMain [data-testid="stExpander"] details[open]>summary:has([data-testid="stExpanderIcon"])::after {
  transform:rotate(225deg);margin-bottom:-.2rem}
.stMain [data-testid="stExpander"] summary p {font-weight:650;font-size:1.07rem}
.stMain details[open]>summary {background:#eef6f1}
.stMain [data-testid="stExpander"] summary [data-testid="stIconMaterial"] {color:#166354}
.stMain [data-testid="stButton"] button[kind="primary"] {background:var(--green);color:white}
.stMain [data-testid="stButton"] button[kind="primary"]:hover {background:#0b4c40}
.stMain [data-testid="stButton"] button[kind="primary"] p {font-weight:700}
.ch-brand {text-align:center;padding:1rem 0 .65rem}
.stMain .ch-brand h1 {display:flex;align-items:center;justify-content:center;gap:.54rem;
  font-size:2.55rem;font-weight:850;color:#114e41;letter-spacing:-.055em;line-height:1.25;margin:0;padding:0}
.ch-brand img {width:3.35rem;height:auto}
.ch-brand p span {display:block}
.stMain .ch-brand p {font-size:1.22rem;line-height:1.55;margin:1rem auto 0;
  color:#284d43;max-width:19em;text-wrap:balance;font-weight:550}
.stMain .ch-compact {padding:0 0 .2rem}
.stMain .ch-compact h1 {font-size:1.48rem;gap:.32rem}
.ch-compact img {width:1.95rem}
.ch-safe {font-size:.94rem;line-height:1.55;text-align:center;color:#445f56;word-break:keep-all;text-wrap:balance}
.ch-safe strong {color:#23473e;font-size:1rem}
.st-key-camera-start button,.st-key-confirm button {min-height:3.85rem}
.st-key-camera-start button p,.st-key-confirm button p {font-size:1.24rem!important}
.st-key-camera-start button [data-testid="stIconMaterial"] {font-size:1.5rem}
.stMain [data-testid="stFileUploaderDropzone"] {
  display:block;padding:0;border:0;background:none;width:100%;min-height:0}
.stMain [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"]:not([aria-label^="Cancel"]) {
  width:100%;min-height:3.8rem;background:white;color:var(--green);border:2px solid var(--green);
  font-size:0;display:flex;align-items:center;justify-content:center;gap:.55rem}
.stMain [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"]:hover {background:#eff8f4}
.stMain [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"]:not([aria-label^="Cancel"])>*,
.stMain [data-testid="stFileUploaderDropzoneInstructions"] {display:none}
.stMain [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"]:not([aria-label^="Cancel"]):before {
  content:"";width:1.35rem;height:1.35rem;background:center/contain no-repeat
  url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23126153' stroke-width='2' stroke-linejoin='round'%3E%3Crect x='2.5' y='3' width='19' height='18' rx='3'/%3E%3Ccircle cx='8' cy='9' r='1.5'/%3E%3Cpath d='m3 18 5-5 4 4 5-6 4 4'/%3E%3C/svg%3E")}
.stMain [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"]:not([aria-label^="Cancel"]):after {
  content:"사진 가져오기";font-size:1.23rem;font-weight:700}
.ch-line {font-size:1.21rem;line-height:1.55;word-break:keep-all;overflow-wrap:anywhere}
.ch-summary {text-align:center; padding:.9rem .45rem 1.05rem;border-top:1px solid var(--line)}
.stMain .ch-summary h2 {margin:0;padding:0;font-size:1.28rem;line-height:1.4}
.ch-amount {font-size:clamp(1.85rem,8vw,2.6rem);font-weight:800;color:#0e5344;
  letter-spacing:-.045em;line-height:1.3;overflow-wrap:anywhere;margin:.35rem auto .65rem}
.ch-date {font-size:1.17rem;font-weight:650;word-break:keep-all;line-height:1.55}
.ch-left {display:inline-block;margin-top:.48rem;color:#115947;font-weight:750;
  font-size:1.05rem;line-height:1.55; background:#e5f3eb; padding:.2rem .86rem;border-radius:10px}
.ch-soon {background:#fff1cb;color:#79450c}
.ch-attention {background:#fde7db;color:#8b341a}
.ch-next {padding:.9rem 1.1rem;background:#edf5ef;border-radius:14px;line-height:1.6;
  font-size:1.12rem;word-break:keep-all;overflow-wrap:anywhere}
.ch-next strong {color:#145848;display:block;font-size:1rem;margin-bottom:.15rem}
.ch-footer {margin-top:.55rem;text-align:center;font-size:.9rem;word-break:keep-all;line-height:1.6;color:#506860;text-wrap:balance}
.ch-compact h1 {scroll-margin-top:1rem}
.ch-brand h1 {scroll-margin-top:2rem}
.stMain [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .ch-brand) {gap:.8rem}
.stMain [data-testid="stExpander"] details:has([data-testid="stExpanderIcon"])>summary {gap:.35rem}
@media(max-width:600px) {
 .stMainBlockContainer {padding:1.1rem 1rem 2.2rem}
 .stMain .ch-brand p {font-size:clamp(18px,5vw,21px)}
 .ch-brand {padding:.65rem 0 .4rem}
 .ch-summary {padding:.75rem 0 .35rem}
 .ch-date {font-size:1.09rem}
 .stMain [data-testid="stExpander"] details>summary {padding:.55rem .65rem}
}
</style>"""

# 접근성 도구에도 영어 기본 동작명 대신 화면에 보이는 한국어 이름을 전달한다.
LABEL_UPLOAD = """<script>
requestAnimationFrame(() => {
 const area = document.querySelector('[data-testid="stFileUploaderDropzone"]');
 area?.querySelector('button[data-testid="stBaseButton-secondary"]:not([aria-label])')?.setAttribute('aria-label','사진 가져오기');
 area?.querySelector('input[type=file]')?.setAttribute('aria-label','사진 가져오기');
});
</script>"""


def brand(home: bool) -> str:
    first, second = SLOGAN.split(", ")
    subtitle = f'<p aria-label="{SLOGAN}">{first}, <span>{second}</span></p>' if home else ''
    return (f'<div class="ch-brand{"" if home else " ch-compact"}">'
            f'<h1><img src="{LOGO_IMAGE}" alt="">챙김</h1>{subtitle}</div>')


def date_text(due: str) -> str:
    date = dt.date.fromisoformat(due)
    return f"{date.year}년 {date.month}월 {date.day}일"


def time_left(days: int) -> str:
    if days < 0:
        return f"{-days}일 지났어요"
    if days == 0:
        return "오늘까지예요"
    if days == 1:
        return "내일까지예요 · 1일 남았어요"
    return f"{days}일 남았어요"


def summary(kind: str, amount: int, due: str, stage: str, days: int, *, practice=False) -> str:
    """의견 제출과 납부를 구분하고, 기한이 지나도 미납으로 단정하지 않는다."""
    label = "의견 제출 기한" if stage == "opinion" else "납부 기한"
    heading = "과태료 사전통지서" if stage == "opinion" else escape(kind) + " 고지서"
    urgency = " ch-attention" if days <= 0 else " ch-soon" if days <= 3 else ""
    heading = ("연습용 " if practice else "") + heading
    return (f'<section class="ch-summary"><h2>{heading}</h2>'
            f'<div class="ch-amount">{amount:,}원</div>'
            f'<div class="ch-date">{label} · {date_text(due)}</div>'
            f'<div class="ch-left{urgency}">{time_left(days)}</div></section>')
