from client.modules.groupManagement.messageJobs import GroupMessageJobs, GroupMessageStartRequest
from client.modules.groupManagement.scrapeRoutes import checkGroupAccount, groupFriendJobs
from fastapi import APIRouter, HTTPException
router = APIRouter(tags=["Group Messages"])
groupMessageJobs = GroupMessageJobs(groupFriendJobs)
@router.post("/api/tools/groupMessages/start")
async def startGroupMessages(req: GroupMessageStartRequest):
  checkGroupAccount(req.accountID)
  try:
    return groupMessageJobs.start(req)
  except ValueError as exc:
    raise HTTPException(409 if req.accountID in groupFriendJobs.busy else 400, str(exc))
@router.get("/api/tools/groupMessages/jobs/{jobID}")
async def getGroupMessageJob(jobID: str):
  from client.API.localServer import requireValidLicense
  requireValidLicense()
  job = groupMessageJobs.jobs.get(jobID)
  if not job:
    raise HTTPException(404, "Tiến Trình Ko Còn Tồn Tại Sau Khi Khởi Động Lại Ứng Dụng")
  return groupMessageJobs.public(job)
@router.post("/api/tools/groupMessages/jobs/{jobID}/stop")
async def stopGroupMessageJob(jobID: str):
  if jobID not in groupMessageJobs.jobs:
    raise HTTPException(404, "Ko Tìm Thấy Tiến Trình")
  return groupMessageJobs.stop(jobID)
@router.get("/api/tools/groupMessages/quota/{accountID}")
def getGroupMessageQuota(accountID: str):
  checkGroupAccount(accountID, requireLoggedIn=False)
  return groupMessageJobs.quota(accountID)