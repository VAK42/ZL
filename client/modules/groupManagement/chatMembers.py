import unicodedata
import re
def cleanMemberName(value):
  value = unicodedata.normalize("NFC", " ".join((value or "").split()))
  return re.sub(r"\s*[:：]\s*$", "", value).strip()
memberScript = r"""({action, target, marker}) => {
    const visible=el=>el.getClientRects().length>0;
    const norm=s=>(s||'').normalize('NFC').replace(/\s+/g,' ').replace(/\s*[:：]\s*$/,'').trim();
    const root=document.body;
    const selectors='.message-sender-name-content, .card-sender-name, .chat-message-sender-name';
    const nodes=Array.from(root.querySelectorAll(selectors)).filter(visible);
    const identity=el=>{
        const direct=[el,...el.querySelectorAll('[data-ava-uid], [data-uid], [data-user-id]')]
            .map(n=>n.getAttribute('data-ava-uid')||n.getAttribute('data-uid')||n.getAttribute('data-user-id')).find(Boolean);
        if(direct) return direct;
        const message=el.closest('[data-qid]');
        const match=(message?.getAttribute('data-qid')||'').match(/@\d+_(\d+)_g\d+$/);
        return match ? match[1] : '';
    };
    const info=el=>({name:norm(el.getAttribute('title')||el.textContent),userID:identity(el),
        source:'Lịch sử Chat',role:'Tương tác Chat',profilePath:'chat'});
    const valid=m=>m.name && !/^(bạn|tôi|you|me|@all|báo cho cả nhóm)$/i.test(m.name);
    let scroller=null;
    for(let el=nodes[0]?.parentElement || root;el && el!==document.body;el=el.parentElement) {
        if(el.scrollHeight>el.clientHeight+5 && /auto|scroll/.test(getComputedStyle(el).overflowY)) { scroller=el;break; }
    }
    if(action==='reset') {
        if(scroller) {scroller.scrollTop=scroller.scrollHeight;scroller.dispatchEvent(new Event('scroll',{bubbles:true}));}
        return {};
    }
    if(action==='locate') {
        const matches=nodes.filter(el=>{
            const m=info(el);
            return valid(m) && (target.userID ? m.userID===String(target.userID) : m.name===norm(target.name));
        });
        const ids=new Set(matches.map(identity).filter(Boolean));
        if(!target.userID && (ids.size>1 || (matches.length>1 && !ids.size))) return {ambiguous:true};
        if(matches.length) {
            matches[0].setAttribute('zpGroupFriendTarget',marker);
            return {found:true,...info(matches[0]),target_kind:'chat'};
        }
    }
    const members=nodes.map(info).filter(valid);
    let bottom=true;
    if(scroller) {
        const old=scroller.scrollTop;
        scroller.scrollTop=Math.max(0,old-Math.max(500,scroller.clientHeight*0.8));
        scroller.dispatchEvent(new Event('scroll',{bubbles:true}));
        bottom=old===scroller.scrollTop;
    }
    return {members,bottom};
}"""
mentionPatterns = r"""() => Array.from(document.querySelectorAll('.mention-popover__item, .mention-item, .RichInput__mention-item'))
    .filter(el=>el.getClientRects().length).map(el=>{
        const name=(el.getAttribute('title')||el.querySelector('.tg-name, .truncate')?.textContent||'').replace(/\s+/g,' ').trim();
        const uid=el.querySelector('[data-ava-uid], [data-uid], [data-user-id]');
        return {name,userID:uid?.getAttribute('data-ava-uid')||uid?.getAttribute('data-uid')||uid?.getAttribute('data-user-id')||'',
                source:'Gợi ý @Tag',role:'Thành viên',profilePath:'mention'};
    }).filter(m=>m.name && !/^(bạn|tôi|@all|báo cho cả nhóm)$/i.test(m.name))"""
async def chatMembers(page, action="read", target=None, marker=None):
  return await page.evaluate(memberScript, {"action": action, "target": target, "marker": marker})