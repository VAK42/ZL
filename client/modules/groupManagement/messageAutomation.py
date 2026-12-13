import asyncio
import uuid
import re
editableSelector = ':is([contenteditable="true"], [contenteditable="plaintext-only"], textarea, input:not([type="file"]))'
editorRoot = ':is(#richInput, [data-id="richInput"], .chat-input)'
editorSelector = f'{editorRoot}{editableSelector}:visible, {editorRoot} {editableSelector}:visible'
async def prepareGroupEditor(page, *, timeout=5000):
  editor = page.locator(editorSelector).first
  if not await editor.count():
    root = page.locator('#richInput:visible, [data-id="richInput"]:visible, .rich-input:visible').first
    if await root.count():
      try:
        await root.click(timeout=min(timeout, 1500))
      except Exception:
        pass
  await editor.wait_for(state="visible", timeout=timeout)
  if not await editor.isEditable():
    raise ValueError("Nhóm Ko Cho Phép Nhập Tin Nhắn")
  return editor
observeScript = r"""({action, marker, baseline=[], content='', kind='text', count=0}) => {
    const visible = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
    const hasVisible = (el, selector) => (el.matches(selector) && visible(el)) || [...el.querySelectorAll(selector)].some(visible);
    const own = '.message-frame.me, .message-non-frame.me, .img-msg-v2.-me, [data-id="div_SentMsg_Photo"], [data-id="div_LastSentMsg_Photo"], .message-wrapper--me .message-frame, [data-id="div_SentMsg_Text"], .message-out, .chat-message.me, .message-item.me, .chat-item.me, .message-item--me, .is-self, .from-me, [data-is-me="true"]';
    const rows = [...new Set([...document.querySelectorAll(own)].flatMap(el => {
        const frame=el.closest('[data-qid]');
        if (frame) return [frame];
        const frames=[...el.querySelectorAll('[data-qid]')].filter(node=>{
            const parent=node.parentElement?.closest('[data-qid]');
            return !parent || !el.contains(parent);
        });
        return frames.length ? frames : [el];
    }))];
    const id = el => el.getAttribute('data-qid') || el.getAttribute('data-msg-id') || el.id;
    if (action === 'snapshot') {
        rows.forEach(el => el.setAttribute('data-group-message-before', marker));
        return rows.map(id).filter(Boolean);
    }
    const fresh = rows.filter(el => !baseline.includes(id(el)) && el.getAttribute('data-group-message-before') !== marker);
    const alerts = [...document.querySelectorAll('[role="alert"], .toast, .z-notification, .zl-mini-notification')]
        .filter(visible).map(el => el.innerText).join(' ').toLowerCase();
    if (/bị giới hạn|thao tác quá nhanh|gửi quá nhiều|tạm thời không thể gửi/.test(alerts))
        return {status:'rateLimited', detail:'Zalo Đang Giới Hạn Gửi Tin. Đã Dừng Tác Vụ.'};
    const scope = el => el.closest('.chat-message.me, .chat-item.me') || el;
    const failed = '.msg-error, .chat-message-error, .msg-failed, [data-status="failed"]';
    if (fresh.some(el => hasVisible(el, failed) || hasVisible(scope(el), failed)))
        return {status:'failed', detail:'Zalo Báo Gửi Nội Dung Thất Bại'};
    const ack = el => {
        const bubble=scope(el);
        const pending = '[data-status="pending"], [data-status="sending"], .msg-sending, .message-sending';
        if (hasVisible(el, pending) || hasVisible(bubble, pending)) return false;
        const status = el.matches('[data-status]') && visible(el) ? el : [...bubble.querySelectorAll('.bubble-message-status, .message-status, .msg-status, .chat-message-status, [data-status]')].find(visible);
        const text = [status?.innerText, status?.getAttribute('title'), status?.getAttribute('data-status')].join(' ');
        if (/đang gửi|chờ gửi|sending|pending/i.test(text)) return false;
        if (/đã gửi|đã nhận|đã xem|\bsent\b|delivered|seen/i.test(text)
            || bubble.querySelector('[data-status="sent"], [data-status="delivered"], .fa-Sent, .fa-Received, .fa-Seen, .bubble-message-status .fa-Duo_Check_24_Line')) return true;
        const qid = (el.getAttribute('data-qid') || '').match(/^(\d+)@(\d+)_0_g\d+$/);
        return !!qid && /[1-9]/.test(qid[1]) && qid[1] !== qid[2]
            && (el.matches('.message-frame.me, .img-msg-v2.-me, [data-id="div_SentMsg_Photo"], [data-id="div_LastSentMsg_Photo"]')
                || !!el.closest('.message-wrapper--me, .chat-message.me, .chat-item.me'));
    };
    if (kind === 'text') {
        const norm = s => (s || '').replace(/\s+/g,' ').trim();
        const confirmed = fresh.some(el => ack(el) && [...el.querySelectorAll('[data-component="message-text-content"], .text-message__container, .card-text, .text, .message-content, .text-content')]
            .some(text => norm(text.innerText) === norm(content)));
        if (confirmed) return {status:'sent', detail:'Zalo Xác Nhận Đã Gửi Tin Nhắn'};
    } else {
        const images = new Set();
        fresh.filter(ack).forEach(el => el.querySelectorAll('img').forEach(img => {
            const decoration=img.closest('[class*="avatar"], [class*="emoji"], [class*="sticker"], .message-reaction-container, .reaction-emoji-list, .msg-reaction-icon, .reacts-list, .react-icon, .default-react-icon-thumb, .message-status, .msg-status');
            if (img.getAttribute('src') && !(decoration && el.contains(decoration)))
                images.add(id(el) + ':' + (img.getAttribute('data-image-id') || img.id || img.getAttribute('src')));
        }));
        if (images.size >= count) return {status:'sent', detail:`Zalo Xác Nhận Đã Gửi ${count} Ảnh`};
    }
    return null;
}"""
imagePreviewSelector = r"""() => {
    try {
        let req=window.__zaloProWpRequire;
        if (!req && window.webpackJsonp) {
            const key='__groupimage_preview__';
            window.webpackJsonp.push([[key], {[key]:function(m,e,r){req=r;}}, [[key]]]);
            window.__zaloProWpRequire=req;
        }
        if (!req) return false;
        const wins=Object.values(req('k+R1')?.default?.wins || {});
        const frames=[...document.querySelectorAll('.message-frame[data-qid], .img-msg-v2[data-qid], .message-non-frame [data-qid]')]
            .filter(el=>el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden');
        const group=frames.at(-1)?.getAttribute('data-qid')?.match(/_g(\d+)$/)?.[1];
        const controllers=wins.map(win=>win?.controller).filter(ctrl=>ctrl?.convId && typeof ctrl._hasPreviewImage==='function')
            .filter(ctrl=>!group || String(ctrl.convId).replace(/^g/,'')===group);
        return controllers.length===1 && !!controllers[0]._hasPreviewImage();
    } catch (_) { return false; }
}"""
async def waitDelivery(page, state, *, timeout=12):
  deadline = asyncio.get_running_loop().time() + timeout
  while asyncio.get_running_loop().time() < deadline:
    result = await page.evaluate(observeScript, {**state, "action": "observe"})
    if result:
      return result
    await asyncio.sleep(0.3)
  return {"status": "unconfirmed", "detail": "Chưa Đọc Được Xác Nhận Gửi Từ Zalo; Hãy Kiểm Tra Hội Thoại"}
async def sendGroupContent(engine, page, groupName, content, images, accountID, stop):
  submitted, textSent = False, False
  try:
    if stop.is_set():
      return {"status": "notProcessed", "detail": "Đã Dừng Trước Khi Gửi"}
    await page.keyboard.press("Escape")
    if not await engine._openGroupByName(page, groupName, accountID=accountID, exact=True):
      return {"status": "notFound", "detail": "Ko Tìm Thấy Duy Nhất 1 Nhóm Đúng Tên"}
    groupIndicator = page.locator('.subtitle__groupmember__content:visible, [data-id="btn_Grp_AddMem"]:visible, [title*="Thêm thành viên"]:visible').first
    if not await groupIndicator.count():
      return {"status": "failed", "detail": "Chưa Xác Nhận Được Đây Là Hội Thoại Nhóm"}
    try:
      chat = await prepareGroupEditor(page)
    except Exception:
      return {"status": "failed", "detail": "Nhóm Khóa Quyền Gửi Tin Hoặc Chưa Có Ô Soạn Tin Sẵn Sàng"}
    if (await chat.inner_text()).strip():
      return {"status": "failed", "detail": "Nhóm Đang Có Bản Nháp. Hãy Xử Lý Bản Nháp Trên Zalo Rồi Gửi Lại"}
    if await page.locator('.chat-input .image-preview:visible, .chat-input-container .image-preview:visible, .chat-input .attach-preview:visible').count():
      return {"status": "failed", "detail": "Nhóm Đang Có Ảnh Đính Kèm Trong Bản Nháp. Hãy Xử Lý Trước Khi Gửi"}
    fileInput, photoButton = None, None
    if images:
      photoButton = page.locator(
        '.fa-Photo_24_Line:visible, [icon="Photo_24_Line"]:visible, [icon="chatbar-photo"]:visible, '
        '[data-translate-title="STR_SEND_PHOTO"]:visible, [data-translate-title="STR_SEND_SINGLE_PHOTO"]:visible, '
        '[title*="Gửi hình ảnh"]:visible, [title="Send photos"]:visible, [data-id="btn_SendPhoto"]:visible'
      ).first
      if not await photoButton.count():
        photoButton = None
        fileInput = page.locator('input[type="file"][accept*="image"]').first
        if not await fileInput.count():
          return {"status": "failed", "detail": "Ko Tìm Thấy Chức Năng Đính Kèm Ảnh Của Zalo"}
      if fileInput is not None and len(images) > 1 and await fileInput.get_attribute("multiple") is None:
        return {"status": "failed", "detail": "Ô Đính Kèm Hiện Tại Ko Hỗ Trợ Nhiều Ảnh"}
    if stop.is_set():
      return {"status": "notProcessed", "detail": "Đã Dừng Trước Khi Gửi"}
    if content.strip():
      state = {"marker": uuid.uuid4().hex, "kind": "text", "content": content}
      state["baseline"] = await page.evaluate(observeScript, {**state, "action": "snapshot"})
      await chat.click()
      await page.keyboard.insert_text(content)
      if stop.is_set():
        await chat.fill("")
        return {"status": "notProcessed", "detail": "Đã Dừng Trước Khi Gửi"}
      submitted = True
      await chat.press("Enter")
      result = await waitDelivery(page, state)
      if result["status"] != "sent":
        return result
      textSent = True
    if images:
      if stop.is_set():
        return {"status": "partial" if textSent else "notProcessed",
            "detail": "Đã Gửi Văn Bản; Đã Dừng Trước Khi Gửi Ảnh" if textSent else "Đã Dừng Trước Khi Gửi Ảnh"}
      state = {"marker": uuid.uuid4().hex, "kind": "images", "count": len(images)}
      state["baseline"] = await page.evaluate(observeScript, {**state, "action": "snapshot"})
      if fileInput is not None:
        submitted = True
        await fileInput.set_input_files(images)
      else:
        async with page.expect_file_chooser(timeout=5000) as chooserInfo:
          await photoButton.click(timeout=4000)
        chooser = await chooserInfo.value
        if stop.is_set():
          await chooser.set_files([])
          return {"status": "partial" if textSent else "notProcessed", "detail": "Đã Dừng Trước Khi Đính Kèm Ảnh"}
        submitted = True
        await chooser.set_files(images)
      for _ in range(8):
        result = await page.evaluate(observeScript, {**state, "action": "observe"})
        if result:
          break
        dialog = page.locator('.preview-modal:visible, [role="dialog"]:visible, .zl-modal:visible, .modal-container:visible').filter(
          has=page.locator('img')).last
        send = dialog.locator('[data-id="btn_Send"]').or_(dialog.locator(
          '[role="button"], button, .z--btn, .z--btn--v2').filter(
          has_text=re.compile(r"^\s*Gửi(?:\s*\(\d+\))?\s*$", re.I))).last
        if await send.count() and await send.isEnabled():
          if stop.is_set():
            await page.keyboard.press("Escape")
            return {"status": "partial" if textSent else "unconfirmed",
                "detail": "Đã Dừng Tại Bước Xem Trước Ảnh; Hãy Kiểm Tra Hội Thoại"}
          await send.click(timeout=4000)
          break
        if await page.evaluate(imagePreviewSelector):
          if stop.is_set():
            return {"status": "partial" if textSent else "unconfirmed",
                "detail": "Đã Dừng; Ảnh Còn Trong Khay Xem Trước Của Zalo"}
          chat = await prepareGroupEditor(page)
          if stop.is_set():
            return {"status": "partial" if textSent else "unconfirmed",
                "detail": "Đã Dừng; Ảnh Còn Trong Khay Xem Trước Của Zalo"}
          if not (await chat.inner_text()).strip():
            await chat.press("Enter")
            break
        await asyncio.sleep(0.3)
      if not result:
        result = await waitDelivery(page, state, timeout=45)
      if result["status"] != "sent":
        if textSent:
          return {"status": "rateLimited" if result["status"] == "rateLimited" else "partial",
              "detail": "Đã Gửi Văn Bản; Ảnh: " + result["detail"]}
        return result
    return {"status": "sent", "detail": "Zalo Xác Nhận Đã Gửi " + (f"Tin Nhắn & {len(images)} Ảnh" if images and textSent else f"{len(images)} Ảnh" if images else "Tin Nhắn")}
  except Exception as exc:
    return {"status": "partial" if textSent else "unconfirmed" if submitted else "failed", "detail": str(exc)}