// Only accept a visible, playable video from this exact note.
(() => {
  const match = location.pathname.match(/^\/(?:explore|discovery\/item|search_result|user\/profile\/[0-9a-f]{24})\/([0-9a-f]{24})\/?$/i);
  if (!match) return null;
  const id = match[1].toLowerCase();
  const visible = el => {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width >= 64 && r.height >= 48 && r.bottom > 0 && r.top < innerHeight &&
      r.left < innerWidth && r.right > 0 && cs.visibility !== 'hidden' && cs.display !== 'none';
  };
  if ([...document.querySelectorAll('.login-container,.login-modal,.login-wrapper,.captcha-container')].some(visible))
    return {status:'login'};
  const panel = document.querySelector('#noteContainer, .note-detail-mask .note-container, .note-detail-mask');
  const detail = window.__INITIAL_STATE__?.note?.noteDetailMap?.[id]?.note;
  if (detail?.noteId && String(detail.noteId).toLowerCase() !== id) return {status:'mismatch'};
  if (['normal','image'].includes(detail?.type)) return {status:'image'};
  const players = [...(panel || document).querySelectorAll('video')].filter(visible);
  if (players.length !== 1) return null;
  const video = players[0];
  if (video.error || video.readyState < 2 || !video.videoWidth || video.mediaKeys) return null;
  // The desktop site can play a finite note through a MediaStream. Its HTML duration
  // is Infinity and its currentSrc is empty. Require the matching note's own duration.
  const sourceSeconds = Number(detail?.video?.media?.video?.duration || detail?.video?.capa?.duration);
  const finite = Number.isFinite(video.duration) && video.duration > 0;
  if (!finite && !(video.srcObject instanceof MediaStream && detail?.type==='video' &&
                   Number.isFinite(sourceSeconds) && sourceSeconds>0)) return null;
  const area = video.getBoundingClientRect();
  const hits=document.elementsFromPoint(Math.max(0,Math.min(innerWidth-1,area.x+area.width/2)),
                                        Math.max(0,Math.min(innerHeight-1,area.y+area.height/2)));
  if (!hits.includes(video) && !(panel && hits.some(el=>panel.contains(el)))) return null;
  const title = (document.querySelector('#detail-title')?.textContent || document.title || '小红书视频')
    .replace(/\s*[-_]\s*小红书\s*$/,'').trim().slice(0,80);
  const candidates = [];
  const streams = Object.values(detail?.video?.media?.stream || {}).filter(Array.isArray).flat()
    .filter(v=>v && v.audioChannels!==0 && (!sourceSeconds || !v.duration || Math.abs(v.duration/1000-sourceSeconds)<3))
    .sort((a,b)=>(a.size||Infinity)-(b.size||Infinity));
  for (const variant of streams) {
    candidates.push(variant.masterUrl);
    if (Array.isArray(variant.backupUrls)) candidates.push(...variant.backupUrls);
  }
  candidates.push(video.currentSrc, video.src);
  for(const meta of document.querySelectorAll('meta[property="og:video"],meta[property="og:video:url"],meta[property="og:video:secure_url"]'))
    candidates.push(meta.content);
  const media = [];
  for (const raw of candidates) {
    if (typeof raw !== 'string' || !/^(https?:)?\/\//i.test(raw)) continue;
    let u;
    try { u = new URL(raw,location.href); } catch { continue; }
    if (u.username || u.password || u.port || !/^([a-z0-9-]+\.)+xhscdn\.com$/i.test(u.hostname) ||
        /\.(m3u8|mpd|m4s)$/i.test(u.pathname)) continue;
    u.protocol = 'https:';
    if (u.href.length<=4096 && !media.includes(u.href)) media.push(u.href);
  }
  if (!media.length) return {status:'stream'};
  return {status:'playable',media:media[0],alternates:media.slice(1,3),title,id,
          seconds:Number.isFinite(sourceSeconds) ? sourceSeconds : video.duration};
})()
