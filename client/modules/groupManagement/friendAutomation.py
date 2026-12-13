from client.modules.groupManagement.memberDOM import memberRows, memberDOM
from client.modules.groupManagement.chatMembers import chatMembers
import asyncio
import uuid
import re
profileRoots = '#FRIEND_PROFILE:visible, .zl-modal__dialog:visible, .modal-container:visible, [role="dialog"]:visible, .pi-container:visible, .profile-container:visible'
pendingMarkers = re.compile(
  r"đã gửi lời mời|thu hồi lời mời|hủy lời mời|^\s*(?:thu hồi|hủy kết bạn)\s*$|đã gửi yêu cầu|chờ đồng ý|đã gửi kết bạn",
  re.I | re.M,
)
alreadyFriendMarkers = re.compile(
  r"xóa bạn|xóa khỏi danh sách bạn bè|bạn bè từ|đã là bạn bè|gọi điện|gọi video|đặt tên gợi nhớ",
  re.I,
)
limitMarkers = re.compile(r"quá nhiều lời mời|quá số lần cho phép|vượt.*giới hạn|tạm.*chặn|không thể gửi lời mời|thử lại sau", re.I)
sentToastMarkers = re.compile(r"(?:gửi lời mời|gửi yêu cầu|kết bạn).*thành công|đã gửi lời mời|đã gửi yêu cầu", re.I)
btnSel = '[data-id="btn_AddFrd"], [data-id="btn_UserInfo_AddFriend"], [data-translate-inner="STR_PROFILE_ADD_FRIEND"], [data-translate-inner="STR_FRIEND_REQ_SEND"], button, [role="button"], .z--btn, .z--btn--v2'
addBtnText = re.compile(r"^\s*(Kết bạn|Gửi kết bạn|Thêm bạn)\s*$", re.I)
pendingBtnText = re.compile(r"^\s*(Hủy kết bạn|Thu hồi lời mời|Thu hồi|Hủy lời mời)\s*$", re.I)
msgBtnText = re.compile(r"^\s*Nhắn tin\s*$", re.I)
toastSel = '[role="alert"]:visible, .toast:visible, .z-toast:visible, .zl-toast:visible, .z-notification:visible, .zl-mini-notification:visible, [class*="toast"]:visible'
async def _locateMemberRow(page, reader, member, marker, fromChat):
  for didReset in (False, True):
    if didReset:
      await reader(page, "reset")
      await asyncio.sleep(0.1)
    for _ in range(20 if fromChat else 220):
      result = await reader(page, "locate", target=member, marker=marker)
      if result.get("ambiguous"):
        return None, {"status": "ambiguous", "detail": "Có Nhiều Thành Viên Cùng Tên, Ko Đủ ID Để Xác Định Người Nhận"}
      if result.get("found"):
        if result.get("isSelf"):
          return None, {"status": "self", "detail": "Bỏ Qua Chính Tài Khoản Đang Chạy"}
        return page.locator(f'[data-group-friend-target="{marker}"]'), None
      if result.get("bottom"):
        break
      await asyncio.sleep(0.12)
  return None, {"status": "notFound", "detail": "Ko Tìm Thấy Hồ Sơ Trong Danh Sách Thành Viên Có Thể Truy Cập"}
async def sendMemberRequest(page, member, greeting, prepareOnly=False, inspectOnly=False):
  marker = str(uuid.uuid4())
  fromChat = member.get("profilePath") == "chat"
  reader = chatMembers if fromChat else memberDOM
  row, errResult = await _locateMemberRow(page, reader, member, marker, fromChat)
  if errResult:
    return errResult
  if not inspectOnly and pendingMarkers.search(await row.inner_text()):
    return {"status": "pending", "detail": "Đang Chờ Xác Nhận"}
  avatar = row.locator('.chat-box-member__info__avatar, .avatar, [class*="avatar"]').first
  target = row if fromChat else avatar if await avatar.count() else row.getByText(member["name"], exact=True).first
  if not await target.count():
    return {"status": "notFound", "detail": "Ko Tìm Thấy Nút Mở Hồ Sơ Thành Viên"}
  await target.click(timeout=5000)
  profile = page.locator(profileRoots).filter(has_not=page.locator(memberRows)).last
  clickedAdd = False
  try:
    await profile.wait_for(state="visible", timeout=8000)
    try:
      await profile.getByText(member["name"], exact=False).first.wait_for(state="visible", timeout=2000)
    except Exception:
      try:
        await profile.locator('.pi-mini-info-section__name, .profile-name, .zl-modal h3, [data-id="lbl_Profile_Name"]').first.wait_for(state="visible", timeout=1500)
      except Exception:
        pass
    add = profile.locator(btnSel).filter(has_text=addBtnText).first
    stillAdd = add
    pendingBtn = profile.locator(btnSel).filter(has_text=pendingBtnText).first
    msgBtn = profile.locator(btnSel).filter(has_text=msgBtnText).first
    actionReady = profile.locator(btnSel).filter(
      has_text=re.compile(r"Kết bạn|Gửi kết bạn|Thêm bạn|Hủy kết bạn|Thu hồi|Hủy lời mời|Xóa bạn|Gọi điện|Nhắn tin", re.I)
    ).first
    try:
      await actionReady.wait_for(state="visible", timeout=2500)
    except Exception:
      pass
    hasAdd = await add.count() > 0 and await add.is_visible()
    if not hasAdd:
      addByID = profile.locator('[data-id="btn_AddFrd"]:visible, [data-id="btn_UserInfo_AddFriend"]:visible, [data-translate-inner="STR_PROFILE_ADD_FRIEND"]:visible').first
      if await addByID.count() and await addByID.is_visible():
        add = addByID
        hasAdd = True
    if not hasAdd:
      profileText = await profile.inner_text()
      hasPendingBtn = await pendingBtn.count() > 0 and await pendingBtn.is_visible()
      if hasPendingBtn or pendingMarkers.search(profileText):
        return {"status": "pending", "detail": "Đang Chờ Xác Nhận"}
      hasMsgBtn = await msgBtn.count() > 0 and await msgBtn.is_visible()
      if hasMsgBtn or alreadyFriendMarkers.search(profileText):
        return {"status": "alreadyFriend", "detail": "Đã Là Bạn Bè"}
      rowAdd = row.locator('[data-id="div_MemItem_AddFrd"]:visible').first
      if not inspectOnly and await rowAdd.count() and await rowAdd.is_visible():
        add = rowAdd
      else:
        return {"status": "unavailable", "detail": "Hồ Sơ Ko Có Nút Kết Bạn Khả Dụng"}
    if inspectOnly:
      UID = await profile.locator('[data-ava-uid]').first.get_attribute('data-ava-uid') if await profile.locator('[data-ava-uid]').count() else member.get('userID', '')
      return {"status": "canAdd", "userID": UID, "detail": "Hồ Sơ Hiện Có Thể Gửi Lời Mời Kết Bạn"}
    await add.click(timeout=4000)
    clickedAdd = True
    dialog = page.locator(profileRoots).filter(has=page.locator('textarea, input[placeholder*="lời chào"]')).last
    try:
      await dialog.wait_for(state="visible", timeout=2500)
    except Exception:
      for scope in [row, profile, page.locator(toastSel)]:
        for index in range(await scope.count()):
          text = await scope.nth(index).inner_text()
          if limitMarkers.search(text):
            return {"status": "rateLimited", "detail": "Zalo Từ Chối Hoặc Giới Hạn Gửi Lời Mời; Đã Dừng", "halt": True}
          if not await stillAdd.is_visible() and (pendingMarkers.search(text) or sentToastMarkers.search(text)):
            return {"status": "sent", "detail": "Zalo Xác Nhận Đã Gửi Lời Mời"}
      return {"status": "unconfirmed", "detail": "Chưa Thấy Xác Nhận Gửi Từ Zalo; Ko Tự Thử Lại"}
    field = dialog.locator('textarea, input[placeholder*="lời chào"]').first
    if greeting:
      await field.fill(greeting)
      await asyncio.sleep(0.12)
    confirm = dialog.locator('[data-id="btn_AddFrd_Add"], [data-translate-inner="STR_FRIEND_REQ_SEND"], button, [role="button"], .z--btn, .z--btn--v2').filter(
      has_text=re.compile(r"^\s*(Kết bạn|Gửi lời mời|Gửi yêu cầu|Gửi kết bạn)\s*$", re.I)).last
    if not await confirm.is_visible():
      return {"status": "failed", "detail": "Ko Tìm Thấy Nút Xác Nhận Lời Mời"}
    if prepareOnly:
      return {"status": "ready", "detail": "Đã Điền Lời Chào & Xác Định Nút Gửi; Chưa Bấm Gửi"}
    await confirm.click(timeout=4000)
    await asyncio.sleep(0.3)
    for _ in range(12):
      for scope in [row, profile, dialog, page.locator(toastSel)]:
        for index in range(await scope.count()):
          text = await scope.nth(index).inner_text()
          if limitMarkers.search(text):
            return {"status": "rateLimited", "detail": "Zalo Từ Chối Hoặc Giới Hạn Gửi Lời Mời; Đã Dừng", "halt": True}
      if not await dialog.is_visible():
        confirmed = False
        if await profile.count() and await profile.is_visible():
          if not await stillAdd.is_visible() and ((await pendingBtn.count() and await pendingBtn.is_visible()) or pendingMarkers.search(await profile.inner_text())):
            confirmed = True
        if not confirmed:
          for scope in [row, page.locator(toastSel)]:
            for index in range(await scope.count()):
              text = await scope.nth(index).inner_text()
              if pendingMarkers.search(text) or sentToastMarkers.search(text):
                confirmed = True
                break
            if confirmed:
              break
        if confirmed:
          await asyncio.sleep(0.2)
          for scope in [row, profile, page.locator(toastSel)]:
            for index in range(await scope.count()):
              if limitMarkers.search(await scope.nth(index).inner_text()):
                return {"status": "rateLimited", "detail": "Zalo Từ Chối Hoặc Giới Hạn Gửi Lời Mời; Đã Dừng", "halt": True}
          if await profile.count() and await profile.is_visible() and await stillAdd.is_visible():
            return {"status": "unconfirmed", "detail": "Chưa Thấy Xác Nhận Gửi Từ Zalo; Ko Tự Thử Lại"}
          return {"status": "sent", "detail": "Zalo Xác Nhận Đã Gửi Lời Mời"}
      await asyncio.sleep(0.2)
    return {"status": "unconfirmed", "detail": "Chưa Thấy Xác Nhận Gửi Từ Zalo; Ko Tự Thử Lại"}
  except Exception as exc:
    return {"status": "unconfirmed" if clickedAdd else "failed", "detail": str(exc)}
  finally:
    try:
      for _ in range(2):
        if not await profile.count():
          break
        close = profile.locator('.modal-header-icon, .modal-close, [aria-label="Close"]').last
        if await close.count() and await close.is_visible():
          await close.click(timeout=1500)
        else:
          await page.keyboard.press("Escape")
        await asyncio.sleep(0.08)
      if await profile.count():
        await profile.wait_for(state="hidden", timeout=1000)
      if await row.count():
        await row.evaluate("el => el.removeAttribute('zpGroupFriendTarget')")
    except Exception:
      pass
async def inspectMemberProfile(page, member):
  result = await sendMemberRequest(page, member, "", inspectOnly=True)
  return {"friendState": result["status"], "profileResolved": result["status"] in {"canAdd", "pending", "alreadyFriend", "unavailable", "self"},
    "userID": result.get("userID") or member.get("userID", ""), "resolutionDetail": result["detail"]}