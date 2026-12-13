memberRows = '[data-id="div_MemList_MemItem"], .chat-box-member__info, .chat-box-member__info__v2, .member-item, .chat-info-member-item, [data-id*="member-item"], .group-member-item, .community-member-item'
memberRoots = '[data-id="div_MemList_MemList"], #member-group, .chat-box-member, .community-member-list'
DOMScript = r"""({action, target, marker, rowSelectors, rootSelectors, stepRatio}) => {
  const visible = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const norm = s => (s || '').normalize('NFC').replace(/\s+/g, ' ').trim();
  const hasVisibleRow = container => Array.from(container.querySelectorAll(rowSelectors)).some(visible);
  const explicitWithRows = Array.from(document.querySelectorAll(rootSelectors)).find(el => visible(el) && hasVisibleRow(el));
  const fallbackWithRows = Array.from(document.querySelectorAll('.modal-container, [role="dialog"], #chat-info, #chatInfo, .chat-info, .chat-info-v2, [data-id="chat-info-view"], .right-sidebar'))
    .find(el => visible(el) && hasVisibleRow(el));
  const explicitAny = Array.from(document.querySelectorAll(rootSelectors)).find(visible);
  const root = explicitWithRows || fallbackWithRows || explicitAny;
  if (!root) return {members:[], missing:true, bottom:true};
  const rows = Array.from(root.querySelectorAll(rowSelectors)).filter(el => visible(el) && !el.querySelector(rowSelectors));
  const nameSels = ['.chat-box-member__info__name .truncate', '.chat-box-member__info__name', '.member-name', '.chat-info-member-name', '.truncate', '[class*="name"]'];
  const info = row => {
    let nameEl = null;
    for (const sel of nameSels) {
      const candidate = row.querySelector(sel);
      if (candidate && visible(candidate) && norm(candidate.textContent || candidate.getAttribute('title'))) {
        nameEl = candidate;
        break;
      }
    }
    const rawLine = (row.innerText || '').split('\n')[0];
    const name = norm(nameEl?.getAttribute('title') || nameEl?.textContent || row.getAttribute('title') || rawLine).replace(/\s*\((?:Bạn|Tôi)\)\s*$/i, '');
    const identity = [row,...row.querySelectorAll('[data-uid], [data-user-id], [data-member-id], [data-ava-uid]')]
      .map(el => el.getAttribute('data-uid') || el.getAttribute('data-user-id') || el.getAttribute('data-member-id') || el.getAttribute('data-ava-uid'))
      .find(Boolean) || '';
    const text = norm(row.innerText);
    const self = !!row.querySelector('[data-translate-inner="STR_YOU"]') || /\((Bạn|Tôi)\)/i.test(text);
    const pending = /đã gửi lời mời|thu hồi lời mời|hủy lời mời|hủy kết bạn/i.test(text);
    const add = row.querySelector('[data-id="div_MemItem_AddFrd"]');
    return {name, userID:identity, isSelf:self,
      role:/trưởng nhóm|chủ phòng/i.test(text) ? 'Trưởng Nhóm' : /phó nhóm|quản trị viên/i.test(text) ? 'Phó Nhóm' : 'Thành Viên',
      friendState:self ? 'self' : pending ? 'pending' : add ? 'canAdd' : 'unknown'};
  };
  let scroller = null;
  for (let el=rows[0]?.parentElement || root; el && el !== document.body && el !== document.documentElement; el=el.parentElement) {
    if (el.id === 'root' || el.id === 'app' || el.id === 'container') break;
    const oy = getComputedStyle(el).overflowY;
    if (el.scrollHeight > el.clientHeight + 5 && /auto|scroll|overlay/.test(oy)) {
      scroller = el;
      break;
    }
  }
  if (!scroller) {
    scroller = Array.from(root.querySelectorAll('*')).find(el => visible(el) && el.scrollHeight > el.clientHeight + 5 && /auto|scroll|overlay/.test(getComputedStyle(el).overflowY)) || null;
  }
  if (!scroller) {
    scroller = [root, ...Array.from(root.querySelectorAll('*'))].find(el => visible(el) && el.scrollHeight > el.clientHeight + 5 && el.matches('[data-id="div_MemList_MemList"], #member-group, .ReactVirtualized__Grid, .ReactVirtualized__List')) || null;
  }
  if (action==='reset') {
    if (scroller) { scroller.scrollTop=0; scroller.dispatchEvent(new Event('scroll',{bubbles:true})); }
    return {missing:false};
  }
  if (action==='locate') {
    const matches=rows.filter(row => {
      const m=info(row);
      return target.userID ? m.userID===String(target.userID) : norm(m.name)===norm(target.name);
    });
    if (matches.length>1) return {ambiguous:true};
    if (matches.length===1) {
      matches[0].setAttribute('zpGroupFriendTarget',marker);
      return {found:true,...info(matches[0])};
    }
  }
  document.querySelectorAll('[zpMemMore="1"]').forEach(el => el.removeAttribute('zpMemMore'));
  const moreBtn = Array.from(root.querySelectorAll('button, a, div, span')).find(el => {
    if (!visible(el) || el.children.length > 1) return false;
    const t = norm(el.innerText || el.textContent);
    return /^(xem thêm|tải thêm|xem thêm thành viên|show more|load more)$/i.test(t);
  });
  if (moreBtn) moreBtn.setAttribute('zpMemMore', '1');
  let expectedCount = 0;
  const countSels = ['.subtitle__groupmember__content', '[data-id="lbl_Grp_MemCount"]', '.chat-box-bar__title', '.chat-box-member__title', '.header-subtitle'];
  for (const sel of countSels) {
    for (const el of document.querySelectorAll(sel)) {
      if (!visible(el)) continue;
      const m = norm(el.innerText).match(/(\d+)\s*(?:thành viên|\)|$)/i) || norm(el.innerText).match(/\((\d+)\)/);
      if (m) { expectedCount = Math.max(expectedCount, parseInt(m[1], 10) || 0); }
    }
  }
  const members=rows.map(info).filter(m=>m.name && !['Bạn','Tôi','Kết bạn','Thêm thành viên','Xem thêm'].includes(m.name));
  let bottom=true;
  let scrollMoved=false;
  if (scroller) {
    const old=scroller.scrollTop;
    const ratio = typeof stepRatio === 'number' && stepRatio > 0 ? stepRatio : 0.5;
    scroller.scrollTop+=Math.max(120,Math.floor(scroller.clientHeight*ratio));
    scroller.dispatchEvent(new Event('scroll',{bubbles:true}));
    scrollMoved = scroller.scrollTop !== old;
    bottom=action==='locate' ? old===scroller.scrollTop : scroller.scrollTop+scroller.clientHeight>=scroller.scrollHeight-5 || old===scroller.scrollTop;
  }
  const rectEl = scroller || root;
  const rect = rectEl.getBoundingClientRect();
  const box = rect && rect.width > 20 && rect.height > 20 ? {x: rect.left + rect.width / 2, y: rect.top + rect.height / 2} : null;
  return {members,bottom,rows_count:rows.length,missing:false,scroll_moved:scrollMoved,has_view_more:Boolean(moreBtn),expectedCount:expectedCount,box};
}"""
async def memberDOM(page, action="read", target=None, marker=None, stepRatio=0.5):
  return await page.evaluate(DOMScript, {"action": action, "target": target, "marker": marker,
                  "rowSelectors": memberRows, "rootSelectors": memberRoots, "stepRatio": stepRatio})