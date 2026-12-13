'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const {analyze} = require('../privacy/rules.js');

// 테스트용으로 만든 조합이다. 실제 금융기관의 계좌 존재 여부와 무관하다.
const value = '123-456-000000';
const payment = '납부 전용 계좌 우리은행 ' + value;
const line = (text, y = 10, confidence = 95, x = 10, width = 220) =>
  ({text, confidence, bbox: {x0: x, y0: y, x1: x + width, y1: y + 20}});
const rows = (...texts) => texts.map((text, i) => line(text, i * 30));
const labels = result => result.sensitive.map(item => item.label);

test('브라우저 전역으로 동작하며 원문과 HTML을 결과로 돌려주지 않는다', () => {
  const context = {window: {}};
  const filename = require.resolve('../privacy/rules.js');
  vm.runInNewContext(readFileSync(filename, 'utf8'), context);
  const result = context.window.NoticeRules.analyze(rows(
    '성명 <img src=x onerror=alert(1)>', '납부계좌 우리은행 ' + value + '</script>'));
  assert.equal(result.accounts.length, 0);
  assert.doesNotMatch(JSON.stringify(result), /<|>|alert|src|script|000000/);
  assert.deepEqual(analyze(null), {sensitive: [], accounts: [], automatic: false, ambiguous: false});
  assert.doesNotThrow(() => analyze([null, {}, {text: 10}]));
});

test('신뢰도가 낮아도 주요 개인정보와 가림 번호를 원본 인덱스에 표시한다', () => {
  for (const [label, text] of [
    ['이름', '고 객 명 홍가상'], ['이름', '납세자 김가상'], ['이름', '세대주 박가상'],
    ['주소', '서울시 가상구 예시로 1'], ['주소', '과세물건 가상구 평화로 45'],
    ['주민등록번호', '800101-1******'], ['차량번호', '승용차 12가3456'],
    ['고객번호', '고 객 번 호 12-0000-0000'], ['계좌번호', '자동 이체 계좌 ****-1234'],
    ['카드번호', '0000-****-0000-****'], ['납부번호', '전자납부번호 11-0000-0-00000000'],
    ['연락처', '031) 000-0000'], ['연락처', '문의처 1588-0000'],
  ]) {
    const result = analyze([line(''), line(text, 40, 20)]);
    assert.ok(result.sensitive.some(item => item.index === 1 && item.label === label), text);
    assert.equal(result.accounts.length, 0);
  }
  const result = analyze(rows('성명', '홍가상', '주소 가상로 10 · 전화 010-0000-0000'));
  assert.ok(result.sensitive.some(item => item.index === 1 && item.label === '이름'));
  assert.ok(labels(result).includes('주소') && labels(result).includes('연락처'));
  assert.deepEqual(analyze(rows('납부기한 2026-12-30', '납부금액 5000000원')).sensitive, []);
});

test('명시적 납부 용도, 은행, 온전한 한 줄 번호가 모두 맞을 때만 한 후보를 반환한다', () => {
  for (const prefix of ['납부 전용 계좌', '가상계좌번호:', '납부계좌', '입 금 계 좌', '입금전용계좌']) {
    const result = analyze(rows('전기요금 청구서', prefix + ' (우리은행) ' + value, '문의 1588-0000'));
    assert.deepEqual(result.accounts, [{index: 1, bank: '우리은행', number: value}], prefix);
    assert.equal(result.ambiguous, false);
    assert.equal(result.automatic, false);
  }
  assert.equal(analyze(rows('납부계좌 KB국민은행 999999000000')).accounts[0].number, '999999000000');
});

test('표 제목과 값이 나뉘어도 인접한 칸만 연결하고 번호가 있는 줄을 가리킨다', () => {
  for (const input of [
    rows('가상계좌', '우리은행', value),
    [line('납부계좌', 0, 95, 0, 110), line('우리은행', 0, 95, 140, 120), line(value, 0, 95, 265)],
    rows('납부 전용 계좌', '우리은행 ' + value), rows('납부계좌 우리은행', value),
  ]) {
    const result = analyze(input);
    assert.deepEqual(result.accounts, [{index: input.length - 1, bank: '우리은행', number: value}]);
    assert.equal(result.sensitive.filter(item => item.label === '계좌번호').length, input.length);
  }
  for (const input of [
    [line('가상계좌', 0), line('우리은행 ' + value, 350)],
    [line('가상계좌', 0), line('우리은행 ' + value, 25, 95, 1500)],
    [{text: '납부계좌', confidence: 96}, line('우리은행 ' + value)],
    [line('입금계좌', 0, 54), line('우리은행 ' + value, 30)],
  ]) {
    assert.deepEqual(analyze(input).accounts, []);
    assert.ok(analyze(input).ambiguous);
  }
});

test('자동이체, 출금, 환급, 결제, 예시, 복수 문서는 납부용 번호와 섞지 않는다', () => {
  for (const text of ['자동 이체', '자동납부 신청', '자동 출금', '정기결제']) {
    const result = analyze(rows(text, payment));
    assert.equal(result.automatic, true);
    assert.ok(result.ambiguous);
    assert.deepEqual(result.accounts, []);
  }
  for (const input of [
    rows('출금계좌', payment), rows('환불 안내', payment), rows('환급 계좌', payment),
    rows('카드번호 0000-****-0000-****', payment), rows('견본', payment), rows('샘플', payment),
    rows(payment, '신한은행 999-000-000000'), rows(payment, '납부계좌 우리은행 100-000-000000'),
    rows('전기요금 청구서', payment, '도시가스 고지서'), rows('납부계좌 가상은행 ' + value),
    rows('납부계좌', '사용불가', '우리은행 ' + value),
  ]) {
    const result = analyze(input);
    assert.deepEqual(result.accounts, []);
    assert.ok(result.ambiguous);
  }
  for (const label of ['자동이체계좌', '출금계좌', '환급계좌', '납부자계좌', '계좌번호', '카드번호', '전자납부번호', '']) {
    assert.deepEqual(analyze(rows(label + ' 우리은행 ' + value)).accounts, [], label);
  }
});

test('문자 오독, 잘림, 번호 조각, 가려진 번호, 불확실한 값은 이어 붙이거나 추정하지 않는다', () => {
  for (const partial of [
    '123-45O-000000', '123-45I-000000', '123-456-00****', '123-456-', '123-456-000000-',
    '123 456 000000', '123-456-000 000', '000000000000', '1234-5678-0000-0000',
    '010-0000-0000', '800101-1000000', '123-456-0', '123-456-000000…', '123-456-000000원',
  ]) {
    const result = analyze(rows('납부계좌 우리은행 ' + partial));
    assert.deepEqual(result.accounts, [], partial);
    assert.ok(result.ambiguous);
  }
  for (const input of [
    rows('납부계좌 우리은행 123-', '456-000000'), rows(payment, '-56'),
    rows('납부계좌 ' + value), rows('납부계좌 우리은행'), rows('납부계좌 (우리은행 ' + value),
    [line(payment, 10, 84)], [{text: payment}], [line(payment, 10, NaN)],
  ]) {
    assert.deepEqual(analyze(input).accounts, []);
    assert.ok(analyze(input).ambiguous);
  }
});
