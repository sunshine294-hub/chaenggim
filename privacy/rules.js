// 브라우저 안에서 원본과 대조할 줄을 고른다. 계좌의 실재 여부, 명의, 납부 가능 여부는 검증하지 않는다.
(function () {
  'use strict';

  const fields = [
    ['이름', /성명|이름|고객명|계약자명?|세대주|예금주|수신인|수취인|받는분|납세자(?!번호)|납부자(?!번호)|명의자|가입자명|귀하$/],
    ['주소', /주소|소재지|거주지|송달지|사용장소|공급장소|사용처|과세물건|위반장소|우편번호|[가-힣]{2,}(?:시|도|군|구|읍|면)[가-힣0-9]+(?:동|리|로|길)\d|\d+동\d+호/],
    ['주민등록번호', /주민번호|주민등록|외국인등록번호|(?:^|\D)\d{2}(?:0[1-9]|1[012])(?:0[1-9]|[12]\d|3[01])-?[0-9*＊●Xx]{7}(?!\d)/],
    ['차량번호', /차량(?:등록)?번호|자동차(?:등록)?번호|차번|차량등록|\d{2,3}[가-힣]\d{4}(?!\d)/],
    ['고객번호', /(?:고객|사용자|계약|관리|수용가|가구|세대|가입자|보험증|증권|사업자등록|납세자|납부자)(?:등록)?번호|고객ID/i],
    ['계좌번호', /계좌|통장번호/],
    ['카드번호', /카드(?:승인)?번호|(?:^|\D)(?:[0-9*＊Xx]{4}-){3}[0-9*＊Xx]{4}(?!\d)|(?:^|\D)\d{16}(?!\d)/],
    ['납부번호', /(?:전자납부|납부|지로|고지|부과|징수|과세|납세|통지|납입|전용입금)번호/],
    ['연락처', /연락처|전화|휴대폰|핸드폰|팩스|고객센터|문의(?:처|전화|번호)?(?:[:(0-9]|$)|(?:^|\D)(?:0\d{1,2}[-)]?\d{3,4}-?\d{4}|1[568]\d{2}-\d{4})(?!\d)/],
  ];
  const titleOnly = /^(?:성명|이름|고객명|세대주|납세자|납부자|귀하|계약자|예금주|수신인|주소|소재지|과세물건|위반장소|공급장소|사용장소|문의처?|연락처|전화|[가-힣]{1,10}번호|[가-힣]{0,8}계좌)[:：]?$/;
  const purpose = /(?:(?:납부|입금|납입)(?:전용)?(?:가상)?|가상|전용입금|고객전용(?:지정)?|지정)계좌(?:번호)?/;
  const bank = /(?:KB)?국민은행|(?:NH)?농협(?:은행)?|신한은행|우리은행|(?:KEB)?하나은행|(?:IBK)?기업은행|(?:SC)?제일은행|한국씨티은행|산업은행|(?:Sh)?수협은행|카카오뱅크|케이뱅크|토스뱅크|새마을금고|우체국|신협|광주은행|부산은행|경남은행|전북은행|제주은행|대구은행|iM뱅크/;
  const automaticText = /자동(?:이체|납부|납입|결제|출금|인출|차감)|정기결제|CMS출금/i;
  const incompatible = /출금|환불|환급|반환계좌|인출|이체계좌|카드번호|카드결제|카드납부|정기이체|자동이체|입금금지|입금불가|사용불가|해지|폐기|예시|견본|가상은행|샘플|연습용|테스트용/;
  const documentTitle = /고지서|청구서|사전통지서|납입통지서|납부통지서|납부서/g;
  const numberShape = /^(?:\d{12,14}|\d{2,6}(?:-\d{2,7}){2,3})$/;
  const destination = new RegExp('^' + purpose.source + '[:：_]?(' + bank.source + ')[:：_]?([0-9-]+)$');

  function adjacent(a, b) {
    if (!a || !b || ![a.x0, a.y0, a.x1, a.y1, b.x0, b.y0, b.x1, b.y1].every(Number.isFinite)) return false;
    const h = Math.max(a.y1 - a.y0, b.y1 - b.y0);
    if (a.x1 <= a.x0 || b.x1 <= b.x0 || a.y1 <= a.y0 || b.y1 <= b.y0) return false;
    const sameRow = Math.abs(a.y0 + a.y1 - b.y0 - b.y1) <= h;
    if (sameRow) return b.x0 >= a.x1 - h * 0.3 && b.x0 <= a.x1 + h * 12;
    return b.y0 >= a.y1 - h * 0.3 && b.y0 <= a.y1 + h * 1.3 &&
      Math.min(a.x1, b.x1) >= Math.max(a.x0, b.x0) - h;
  }

  function numberLooksComplete(number) {
    const digits = number.replace(/-/g, '');
    return numberShape.test(number) && digits.length >= 11 && digits.length <= 14 &&
      !/^(\d)\1+$/.test(digits) && !/^01[016789]\d{8}$/.test(digits) &&
      !/^\d{2}(?:0[1-9]|1[012])(?:0[1-9]|[12]\d|3[01])\d{7}$/.test(number);
  }

  function analyze(lines) {
    const rows = (Array.isArray(lines) ? lines : []).map(line => {
      const text = typeof line?.text === 'string' ? line.text.trim() : '';
      return {text, compact: text.replace(/\s+/g, ''), box: line?.bbox, score: line?.confidence};
    });
    const marks = rows.map(() => new Set());
    const candidates = [];
    let automatic = false, blocked = false, hasPurpose = false;
    let titles = 0, bankRows = 0, accountRows = 0;
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i], value = row.compact, next = rows[i + 1];
      if (!value) continue;
      const linked = next && adjacent(row.box, next.box);
      const pair = linked ? value + next.compact : value;
      if (automaticText.test(value) || (linked && /자동$/.test(value) && automaticText.test(pair))) automatic = true;
      if (incompatible.test(value)) blocked = true;
      titles += (value.match(documentTitle) || []).length;
      if (bank.test(value) || /[가-힣]은행/.test(value)) bankRows++;
      if (/계좌/.test(value)) accountRows++;
      if (purpose.test(value) || (linked && purpose.test(pair))) hasPurpose = true;
      if (linked && incompatible.test(pair)) blocked = true;

      // 1차 표시는 신뢰도가 낮아도 유지한다. 같은 줄에 여러 항목이 있으면 각각 표시한다.
      for (const [label, pattern] of fields) {
        if (!pattern.test(value)) {
          if (linked && value.length <= 6 && !pattern.test(next.compact) && pattern.test(pair)) {
            marks[i].add(label);
            marks[i + 1].add(label);
          }
          continue;
        }
        marks[i].add(label);
        if (linked && titleOnly.test(value) && !titleOnly.test(next.compact)) marks[i + 1].add(label);
      }
      if (bank.test(value) && /[0-9*＊]/.test(value)) marks[i].add('계좌번호');
      // 날짜와 원화 금액을 긴 식별번호로 잘못 표시하지 않는다.
      const otherNumbers = value.replace(/(?:19|20)\d{2}-\d{1,2}-\d{1,2}|\d+원/g, ' ');
      if (!marks[i].size && /(?:\d[-*＊]?){7,}/.test(otherNumbers)) marks[i].add('식별번호');

      // 제목, 은행명, 전체 번호가 인접한 최대 세 줄에 있는 경우만 받는다.
      // 숫자 조각을 이어 붙이거나 문자를 숫자로 교정하지 않는다.
      let group = '';
      for (let j = i; j < Math.min(i + 3, rows.length); j++) {
        const part = rows[j];
        if (!part.compact || (j > i && !adjacent(rows[j - 1].box, part.box))) break;
        group += part.compact;
        if (!purpose.test(group)) continue;
        hasPurpose = true;
        if (group.length > 96) break;
        const match = destination.exec(group.replace(/\(([가-힣A-Za-z]+)\)|\[([가-힣A-Za-z]+)\]/, '$1$2'));
        if (!match) continue;
        const [, institution, number] = match;
        for (let k = i; k <= j; k++) marks[k].add('계좌번호');
        if (!part.compact.endsWith(number) || /\d\s+\d/.test(part.text) || !numberLooksComplete(number)) continue;
        if (rows.slice(i, j + 1).some(r => !Number.isFinite(r.score) || r.score < 85 || r.score > 100)) continue;
        const after = rows[j + 1];
        if (after && adjacent(part.box, after.box) && /^[-0-9*＊●Xx…]/.test(after.compact)) continue;
        candidates.push({index: j, bank: institution, number});
      }
    }
    const sensitive = [];
    marks.forEach((labels, index) => {
      if (labels.size > 1) labels.delete('식별번호');
      for (const label of labels) sensitive.push({index, label});
    });
    const show = !automatic && !blocked && titles <= 1 && bankRows === 1 &&
      accountRows === 1 && candidates.length === 1;
    return {sensitive, accounts: show ? candidates : [], automatic, ambiguous: hasPurpose && !show};
  }

  const api = Object.freeze({analyze});
  if (typeof window !== 'undefined') window.NoticeRules = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
