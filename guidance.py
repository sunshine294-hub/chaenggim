"""고지서 단계에 맞춘 쉬운 안내와 기기 내 한국어 읽기 도구."""
from __future__ import annotations

import base64
import html
from zipfile import BadZipFile

import mobile_voice


# 신청 가능 여부나 적용 시기를 단정하지 않고 기관에 물어볼 질문으로 안내한다.
_PAYMENT = {
    "fine": (
        "위반 내용이 다르면 이의를 제기하는 방법을 먼저 물어보세요. 한 번에 내기 어렵다면 나눠 낼 수 있는지 문의하세요.",
        "과태료 내용에 이의가 있으면 언제까지 어디에 알려야 하나요? 나눠 내는 방법도 있나요?",
        "제목에서 ‘사전통지’와 ‘부과’를 구분하고, ‘납부기한’과 ‘이의제기’ 옆 날짜를 따로 보세요.",
    ),
    "local_tax": (
        "무슨 세금인지 확인하세요. 한 번에 내기 어렵다면 미루거나 나눠 내는 신청 기한을 먼저 물어보세요.",
        "이번 지방세를 미루거나 나눠 낼 수 있나요? 신청하려면 언제까지 어떤 서류를 내야 하나요?",
        "‘세목’은 세금 종류예요. ‘납부기한’과 ‘기한 내’ 금액을 짝지어 보세요.",
    ),
    "health_insurance": (
        "이번 달 보험료와 밀린 금액을 구분해 보세요. 밀린 금액이 있다면 나눠 낼 수 있는지 공단에 물어보세요.",
        "이번 건강보험료에 지난달까지 밀린 금액도 들어 있나요? 있다면 나눠 낼 수 있나요?",
        "청구한 달을 먼저 보세요. ‘체납’은 전에 내지 못한 금액을 뜻해요.",
    ),
    "electricity": (
        "이번 전기요금에 할인이 이미 들어갔는지 보세요. 표시가 없다면 신청할 수 있는 할인을 물어보세요.",
        "지금 전기요금에 복지할인이 적용돼 있나요? 새로 신청하면 어느 달 고지서에서 확인할 수 있나요?",
        "청구 내역에서 ‘복지할인’이나 ‘할인’ 옆 금액을 찾아보세요. 안 보이면 한전에 확인하세요.",
    ),
    "gas": (
        "우리 집에 가스를 공급하는 회사를 확인하세요. 요금에서 깎아 준 금액이 안 보이면 회사에 신청 방법을 물어보세요.",
        "이번 도시가스요금에 할인이 들어 있나요? 우리 지역에서 신청하려면 무엇을 준비해야 하나요?",
        "고지서에서 공급 회사 이름을 찾고, 요금 내역에 ‘경감’이나 ‘할인’이 있는지 보세요.",
    ),
}


def guide(doc_type: str, stage: str, days_left: int) -> dict[str, str]:
    """확인한 단계만 안내한다. 날짜 경과만으로 미납이나 신청 결과를 판단하지 않는다."""
    if stage == "opinion" and doc_type == "fine":
        lesson = "‘의견제출’ 옆 날짜와 제출 방법을 찾으세요. ‘납부기한’이 따로 적혀 있는지도 보세요."
        if days_left < 0:
            headline = "의견제출 기한이 지났어요. 지금 가능한 절차를 확인하세요."
            action = "새 고지서가 왔는지 보세요. 전에 안내받은 금액이 지금도 맞는지 기관에 물어보세요."
            question = "의견제출 기한이 지났는데 지금도 제 사정을 설명할 수 있나요? 다음에 받을 문서가 있나요?"
        else:
            if days_left == 0:
                headline = "오늘이 의견제출 기한이에요. 접수 시간을 먼저 확인하세요."
            elif days_left <= 3:
                headline = "의견제출 기한이 가까워요. 오늘 제출 방법을 확인하세요."
            else:
                headline = "의견을 낼 수 있는 기간이에요. 오늘은 위반 내용을 살펴보세요."
            action = "내용이 다르거나 금액을 줄일 수 있는지 궁금하면, 돈을 내기 전에 먼저 의견을 내는 방법을 확인하세요."
            question = "과태료 사전통지서를 받았어요. 의견을 내거나 감경을 신청하려면 언제까지 무엇을 어디에 내야 하나요?"
        family = "내가 의견을 낼 수 있는지 직접 물어보려고 해요. 옆에서 답을 같이 들어 주실래요?"
    elif stage == "payment" and doc_type in _PAYMENT:
        action, question, lesson = _PAYMENT[doc_type]
        if days_left < 0:
            headline = "납부기한이 지났어요. 이미 냈는지 먼저 확인하세요."
            action = "낸 기록이 없다면 지금 기준으로 낼 금액을 확인하세요. " + action
            question = "납부기한이 지났어요. 아직 낼 금액이 남았나요? " + question
        elif days_left == 0:
            headline = "오늘이 납부기한이에요. 이미 냈는지와 마감 시간을 확인하세요."
        elif days_left <= 3:
            headline = "납부기한이 가까워요. 오늘은 납부 내역부터 확인하세요."
        else:
            headline = "납부기한 전이에요. 오늘은 청구 내역과 금액을 살펴보세요."
        family = "고지서에 대해 직접 문의하려고 해요. 답을 함께 듣고 다음에 할 일을 같이 적어 주실래요?"
    else:
        if days_left < 0:
            headline = "적힌 날짜가 지났어요. 무슨 날짜인지 먼저 물어보세요."
        elif days_left == 0:
            headline = "적힌 날짜가 오늘이에요. 어떤 기한인지 바로 확인하세요."
        elif days_left <= 3:
            headline = "적힌 날짜가 가까워요. 오늘 어떤 기한인지 확인하세요."
        else:
            headline = "어떤 기한인지 확실하지 않아요. 날짜 옆 글씨를 확인하세요."
        action = "돈을 내는 날인지 의견을 내는 날인지 헷갈리면, 결정하기 전에 보낸 기관에 물어보세요."
        question = "이 날짜가 무슨 기한인가요? 제가 지금 해야 할 일과 다른 기한도 알려 주시겠어요?"
        family = "고지서에 적힌 날짜가 무슨 뜻인지 함께 읽어 주실래요? 제가 직접 확인하고 싶어요."
        lesson = "문서 제목과 날짜 바로 옆에 적힌 ‘납부’, ‘의견제출’, ‘신청’ 같은 말을 함께 보세요."
    return {"headline": headline, "action": action, "question": question, "family": family, "lesson": lesson}


def speech_html(text: str, *, parts=None) -> str:
    """미리 만든 음원을 직접 재생하고 음원 오류 시 기기의 한국어 음성으로 전환한다."""
    audio = ""
    if parts:
        try:
            audio = base64.b64encode(mobile_voice.compose(parts)).decode("ascii")
        except (KeyError, OSError, BadZipFile):
            pass
    return _SPEECH_HTML.replace("{{audio}}", audio).replace("{{message}}", html.escape(text))


_SPEECH_HTML = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root { color-scheme: light; font: 18px/1.35 system-ui, sans-serif; }
body { margin: 0; color: #21433b; }
button { display: flex; align-items: center; justify-content: center; gap: 12px;
         width: 100%; min-height: 64px; padding: 10px; cursor: pointer;
         background: #126153; color: white; border: 0; border-radius: 15px;
         font: inherit; font-size: 1.25rem; font-weight: 700; }
button::before { content: ""; width: 18px; height: 20px; background: currentColor;
                 clip-path: polygon(9% 0, 100% 50%, 9% 100%); }
button[data-playing]::before { clip-path: polygon(5% 0, 38% 0, 38% 100%, 62% 100%, 62% 0, 95% 0, 95% 100%, 5% 100%); }
button:active { background: #0d4b40; }
button:disabled { color: #4a5055; background: #e6eaed; cursor: default; }
button:focus-visible { outline: 3px solid #ffcc5e; outline-offset: -5px; }
[hidden] { display: none; }
audio:not([hidden]) { display: block; width: 100%; height: 48px; }
p { margin: 0; font-size: 16px; word-break: keep-all; }
p:not(.error) { position: absolute; height: 1px; width: 1px; overflow: hidden; clip-path: inset(50%); }
body:has(.error) button { min-height: 50px; }
</style></head><body>
<button type="button" id="read" disabled>읽어 주기</button>
<audio id="player" aria-label="한국어 음성 재생" preload="metadata" hidden></audio>
<p id="status" role="status" aria-live="polite" aria-atomic="true"></p>
<span hidden id="message">{{message}}</span>
<script>
(() => {
  const read = document.getElementById('read');
  const status = document.getElementById('status');
  const text = document.getElementById('message').textContent.trim();
  const player = document.getElementById('player');
  const audio = '{{audio}}';
  let bus;
  try { bus = new BroadcastChannel('chaenggim-guidance'); } catch {}
  const announce = () => bus?.postMessage('playing');
  function show(label, message = '', error = false) {
    read.textContent = label;
    read.toggleAttribute('data-playing', label === '멈춤');
    status.classList.toggle('error', error);
    status.textContent = message;
  }
  function unavailable(message) {
    read.disabled = true;
    show('읽어 주기', message, true);
  }
  function stopWhenInactive(stop) {
    if (bus) bus.onmessage = stop;
    window.addEventListener('pagehide', stop);
    document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  }
  if (audio && player.canPlayType('audio/mpeg')) {
    let failed = false;
    function pause() {
      if (!player.paused) player.pause();
    }
    function fallback() {
      if (failed) return;
      failed = true;
      pause();
      player.hidden = true;
      player.controls = false;
      read.hidden = false;
      read.removeEventListener('click', toggle);
      localSpeech();
    }
    function playError(e) {
      if (failed || e.name === 'AbortError') return;
      if (e.name === 'NotSupportedError') return fallback();
      read.hidden = true;
      player.controls = true;
      player.hidden = false;
      show('읽어 주기', '재생 버튼을 직접 눌러 주세요.', true);
      player.focus();
    }
    function toggle() {
      if (!player.paused) return pause();
      if (player.ended) player.currentTime = 0;
      try { player.play()?.catch(playError); } catch (e) { playError(e); }
    }
    player.addEventListener('error', fallback);
    player.addEventListener('play', () => {
      if (failed || player.paused) return;
      announce();
      show('멈춤', '읽고 있어요.');
    });
    player.addEventListener('pause', () => {
      if (!failed && !player.ended && player.paused) show('이어서 듣기', '잠시 멈췄어요.');
    });
    player.addEventListener('ended', () => {
      if (!failed) show('다시 듣기', '다 읽었어요.');
    });
    read.addEventListener('click', toggle);
    stopWhenInactive(pause);
    read.disabled = false;
    player.src = 'data:audio/mpeg;base64,' + audio;
    return;
  }
  localSpeech();
  function localSpeech() {
    const synth = window.speechSynthesis;
    if (!synth || !window.SpeechSynthesisUtterance || !synth.getVoices) {
      return unavailable('음성 읽기를 지원하지 않아요.');
    }
    if (!text) return unavailable('읽을 내용이 없어요.');
    const localVoice = () => synth.getVoices().find(v =>
      v.localService === true && /^ko(?:[-_]|$)/i.test(v.lang));
    let current = null;
    function refresh() {
      if (current) return;
      if (!localVoice()) return unavailable('기기에 한국어 음성이 없어요.');
      read.disabled = false;
      show('읽어 주기');
    }
    function cancel() {
      if (!current) return;
      current = null;
      synth.cancel();
      show('다시 듣기', '읽기를 멈췄어요.');
    }
    read.addEventListener('click', () => {
      if (current) {
        if (synth.paused) {
          announce();
          synth.resume();
          show('멈춤', '읽고 있어요.');
        } else {
          synth.pause();
          show('이어서 듣기', '잠시 멈췄어요.');
        }
        return;
      }
      const voice = localVoice();
      if (!voice) return refresh();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = voice.lang;
      utterance.voice = voice;
      utterance.rate = 0.9;
      current = utterance;
      show('멈춤', '읽고 있어요.');
      function finish(error) {
        if (current !== utterance) return;
        current = null;
        show('다시 듣기', error ? '읽지 못했어요. 다시 시도해 주세요.' : '다 읽었어요.', error);
      }
      utterance.onend = () => finish(false);
      utterance.onerror = () => finish(true);
      announce();
      try {
        if (synth.paused) synth.resume();
        synth.speak(utterance);
      } catch { finish(true); }
    });
    stopWhenInactive(cancel);
    synth.addEventListener('voiceschanged', refresh);
    refresh();
  }
})();
</script></body></html>"""
