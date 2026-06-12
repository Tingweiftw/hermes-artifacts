/// <reference types="@cloudflare/workers-types" />

interface Artifact {
	id: string;
	html: string;
	title: string;
	created: number;
	public: boolean;
}

interface Env {
	artifact_store: KVNamespace;
	TELEGRAM_BOT_TOKEN: string;
}

function bufToHex(buf: ArrayBuffer): string {
	return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
}

async function verifyTelegramInitData(initData: string, botToken: string): Promise<boolean> {
	if (!initData) return false;
	const params = new URLSearchParams(initData);
	const hash = params.get('hash');
	if (!hash) return false;
	params.delete('hash');
	const sorted = [...params.entries()].sort(([a], [b]) => a.localeCompare(b));
	const dataCheckStr = sorted.map(([k, v]) => k + '=' + v).join('\n');
	const encoder = new TextEncoder();
	const secretKey = await crypto.subtle.importKey('raw', encoder.encode('WebAppData'), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
	const secret = await crypto.subtle.sign('HMAC', secretKey, encoder.encode(botToken));
	const checkKey = await crypto.subtle.importKey('raw', secret, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
	const computedHash = await crypto.subtle.sign('HMAC', checkKey, encoder.encode(dataCheckStr));
	return bufToHex(computedHash) === hash;
}

function generateId(): string {
	const bytes = new Uint8Array(6);
	crypto.getRandomValues(bytes);
	return bufToHex(bytes.buffer);
}

function htmlResponse(body: string, status = 200): Response {
	return new Response(body, { status, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-cache, no-store, must-revalidate' } });
}

function jsonResponse(data: unknown, status = 200): Response {
	return new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-cache, no-store, must-revalidate' } });
}

function timeAgo(ts: number): string {
	const s = Math.floor((Date.now() - ts) / 1000);
	if (s < 60) return s + 's ago';
	if (s < 3600) return Math.floor(s / 60) + 'm ago';
	if (s < 86400) return Math.floor(s / 3600) + 'h ago';
	return Math.floor(s / 86400) + 'd ago';
}

export default {
	async fetch(request: Request, env: Env): Promise<Response> {
		const url = new URL(request.url);
		const method = request.method;

		// POST /api/artifact
		if (method === 'POST' && url.pathname === '/api/artifact') {
			let body: { title?: string; html?: string; public?: boolean };
			try { body = await request.json() as any; } catch { return jsonResponse({ error: 'Invalid JSON' }, 400); }
			if (!body.html || !body.title) return jsonResponse({ error: 'html and title required' }, 400);
			const id = generateId();
			await env.artifact_store.put(id, JSON.stringify({ id, html: body.html, title: body.title, created: Date.now(), public: body.public === true }));
			return jsonResponse({ id, title: body.title });
		}

		// GET /api/artifact/<id>/content — authed content
		const contentMatch = url.pathname.match(/^\/api\/artifact\/([a-f0-9]+)\/content$/);
		if (method === 'GET' && contentMatch) {
			const id = contentMatch[1];
			const raw = await env.artifact_store.get(id);
			if (!raw) return htmlResponse('Not found', 404);
			const a: Artifact = JSON.parse(raw);
			if (a.public) return htmlResponse(a.html);
			const initData = request.headers.get('x-tg-initdata') || '';
			if (!initData) return htmlResponse('Unauthorized', 401);
			const valid = await verifyTelegramInitData(initData, env.TELEGRAM_BOT_TOKEN);
			if (!valid) return htmlResponse('Unauthorized', 401);
			return htmlResponse(a.html);
		}

		// GET /api/artifact/<id> — private -> gallery, public -> content
		const getMatch = url.pathname.match(/^\/api\/artifact\/([a-f0-9]+)$/);
		if (method === 'GET' && getMatch) {
			const id = getMatch[1];
			const raw = await env.artifact_store.get(id);
			if (!raw) return htmlResponse('Not found', 404);
			const a: Artifact = JSON.parse(raw);
			if (a.public) return htmlResponse(a.html);
			// Private — show locked notice + gallery
			return htmlResponse(`<!DOCTYPE html>
<html><head>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Private Artifact</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:system-ui,sans-serif;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;background:var(--tg-theme-bg-color,#0f0f1a);color:var(--tg-theme-text-color,#e0e0e0);padding:24px;text-align:center}
.lock{font-size:48px;margin-bottom:16px}
h2{font-size:18px;margin-bottom:8px}
.desc{font-size:13px;color:var(--tg-theme-hint-color,#888);margin-bottom:20px;line-height:1.5}
.btn{display:inline-block;background:var(--tg-theme-button-color,#0ea5e9);color:var(--tg-theme-button-text-color,#fff);text-decoration:none;padding:12px 24px;border-radius:10px;font-size:14px;font-weight:500}
.btn:hover{opacity:.9}
</style>
</head><body>
<div class="lock">🔒</div>
<h2>Private Artifact</h2>
<div class="desc">"${escHtml(a.title)}" is private.<br>Open it from the Artifacts gallery.</div>
<a class="btn" href="/artifacts/all">Open Gallery</a>
</body></html>`);
		}

		// PATCH /api/artifact/<id>
		if (method === 'PATCH' && getMatch) {
			const id = getMatch[1];
			let body: { public?: boolean; html?: string; title?: string };
			try { body = await request.json() as any; } catch { return jsonResponse({ error: 'Invalid JSON' }, 400); }
			const raw = await env.artifact_store.get(id);
			if (!raw) return jsonResponse({ error: 'Not found' }, 404);
			const a: Artifact = JSON.parse(raw);
			if (body.public !== undefined) a.public = body.public;
			if (body.html !== undefined) a.html = body.html;
			if (body.title !== undefined) a.title = body.title;
			await env.artifact_store.put(id, JSON.stringify(a));
			return jsonResponse({ id, public: a.public, title: a.title });
		}

		// DELETE /api/artifact/<id>
		if (method === 'DELETE' && getMatch) {
			await env.artifact_store.delete(getMatch[1]);
			return jsonResponse({ deleted: getMatch[1] });
		}

		// GET /api/artifacts — JSON
		if (method === 'GET' && url.pathname === '/api/artifacts') {
			const listed = await env.artifact_store.list();
			const artifacts: any[] = [];
			for (const key of listed.keys) {
				const raw = await env.artifact_store.get(key.name);
				if (raw) {
					const a: Artifact = JSON.parse(raw);
					artifacts.push({ id: a.id, title: a.title, created: a.created, public: a.public, age: timeAgo(a.created) });
				}
			}
			artifacts.sort((a: any, b: any) => b.created - a.created);
			return jsonResponse({ artifacts });
		}

		// GET /artifacts/all — gallery
		if (method === 'GET' && (url.pathname === '/artifacts/all' || url.pathname === '/artifacts')) {
			return serveGallery(env);
		}

		return jsonResponse({ error: 'Not found' }, 404);
	},
};

async function serveGallery(env: Env): Promise<Response> {
	const listed = await env.artifact_store.list();
	const cards: any[] = [];
	for (const key of listed.keys) {
		const raw = await env.artifact_store.get(key.name);
		if (raw) {
			const a: Artifact = JSON.parse(raw);
			cards.push({ id: a.id, title: escHtml(a.title), age: timeAgo(a.created), pub: a.public });
		}
	}

	return htmlResponse(`<!DOCTYPE html>
<html><head>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Artifacts</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,system-ui,sans-serif;background:var(--tg-theme-bg-color,#0f0f1a);color:var(--tg-theme-text-color,#e0e0e0);padding:12px;min-height:100vh}
h1{font-size:20px;margin-bottom:4px;color:var(--tg-theme-text-color,#fff)}
.count{font-size:12px;color:var(--tg-theme-hint-color,#888);margin-bottom:12px}
.card{background:var(--tg-theme-secondary-bg-color,#1a1a2e);border:1px solid var(--tg-theme-section-separator-color,#2a2a3e);border-radius:10px;padding:12px;margin-bottom:8px;cursor:pointer;transition:opacity .15s}
.card:active{opacity:.6}
.card-row{display:flex;align-items:center;justify-content:space-between}
.card-left{flex:1;min-width:0}
.card-title{font-size:14px;font-weight:500;margin-bottom:4px;color:var(--tg-theme-text-color,#e0e0e0);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.card-meta{font-size:12px;color:var(--tg-theme-hint-color,#888)}
.copy-btn{flex-shrink:0;width:32px;height:32px;border:none;border-radius:8px;background:transparent;font-size:16px;cursor:pointer;display:flex;align-items:center;justify-content:center;margin-left:8px;transition:background .15s}
.copy-btn:hover{background:var(--tg-theme-section-separator-color,#2a2a3e)}
.copy-btn:active{opacity:.7}
.copy-btn-disabled{opacity:.3;cursor:default}
.copy-btn-disabled:hover{background:transparent}
.badge{font-size:10px;padding:2px 6px;border-radius:4px;margin-left:6px;vertical-align:middle}
.badge-pub{background:#16a34a20;color:#4ade80;border:1px solid #16a34a40}
.badge-priv{background:#6366f120;color:#a5b4fc;border:1px solid #6366f140}
.empty{text-align:center;padding:40px 0;color:var(--tg-theme-hint-color,#666);font-size:14px}
.loading{padding:40px;text-align:center;color:var(--tg-theme-hint-color,#888)}
.spinner{width:24px;height:24px;border:3px solid var(--tg-theme-section-separator-color,#2a2a3e);border-top-color:var(--tg-theme-accent-text-color,#0ea5e9);border-radius:50%;animation:spin .8s linear infinite;margin:0 auto 12px}
@keyframes spin{to{transform:rotate(360deg)}}
.error{color:#dc2626;padding:40px;text-align:center}
</style></head><body>
<h1>Artifacts</h1>
<div class="count" id="count"></div>
<div id="gallery">
<div id="list"></div>
<div class="empty" id="empty">No artifacts yet.</div>
</div>
<div id="content"></div>
<script>
(function(){
var tg = window.Telegram && window.Telegram.WebApp;
try{tg&&tg.ready();tg&&tg.expand()}catch(e){}
var items = ${JSON.stringify(cards)};
var list = document.getElementById('list');
var empty = document.getElementById('empty');
document.getElementById('count').textContent = items.length + ' total';
if(items.length===0){empty.style.display='block';return}

function show(id){
	var url = '/api/artifact/'+id+'/content';
	if(tg&&tg.initData){
		document.getElementById('gallery').style.display='none';
		document.getElementById('content').innerHTML='<div class="loading"><div class="spinner"></div></div>';
		fetch(url,{headers:{'x-tg-initdata':tg.initData}})
		.then(function(r){if(!r.ok)throw new Error(r.status);return r.text()})
		.then(function(html){
			document.getElementById('content').innerHTML='<div style="text-align:left;margin-bottom:12px"><button onclick="location.href=\\'/artifacts/all\\'" style="background:var(--tg-theme-button-color,#0ea5e9);color:var(--tg-theme-button-text-color,#fff);border:none;border-radius:8px;padding:8px 16px;font-size:13px;cursor:pointer">\u2190 Back</button></div>'+html;
			var sc=document.getElementById('content').querySelectorAll('script');
			for(var i=0;i<sc.length;i++){var ns=document.createElement('script');if(sc[i].src)ns.src=sc[i].src;else ns.textContent=sc[i].textContent;sc[i].parentNode.replaceChild(ns,sc[i])}
		})
		.catch(function(e){document.getElementById('content').innerHTML='<div class="error">Error: '+e.message+'</div>'});
	}else{
		window.open('/api/artifact/'+id,'_blank');
	}
}

for(var i=0;i<items.length;i++){
	var c=items[i];
	var card=document.createElement('div');card.className='card';
	var urlBase = window.location.origin;
	card.innerHTML='<div class="card-row"><div class="card-left"><div class="card-title">'+c.title+' <span class="badge badge-'+(c.pub?'pub':'priv')+'">'+(c.pub?'public':'private')+'</span></div><div class="card-meta">'+c.age+'</div></div><button class="copy-btn'+(c.pub?'':' copy-btn-disabled')+'" data-url="'+(c.pub?urlBase+'/api/artifact/'+c.id:'')+'">'+(c.pub?'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>':'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg>')+'</button></div>';
	card.addEventListener('click',function(i){return function(){show(items[i].id)}}(i));
	list.appendChild(card);
}
// Copy buttons — stop propagation so card click doesn't fire
list.querySelectorAll('.copy-btn:not(.copy-btn-disabled)').forEach(function(btn){
	btn.addEventListener('click',function(e){
		e.stopPropagation();
		var url=this.getAttribute('data-url');
		var idx=Array.prototype.indexOf.call(list.children,this.closest('.card'));
		if(navigator.clipboard&&navigator.clipboard.writeText){
			navigator.clipboard.writeText(url).then(function(){
				var card=list.children[idx];
				card.style.transition='background .3s, box-shadow .3s';
				card.style.background='#16a34a30';
				card.style.boxShadow='0 0 20px #16a34a60';
				setTimeout(function(){
					card.style.background='';
					card.style.boxShadow='';
				},800);
				var title=items[idx]?items[idx].title:'';
				showToast('Link copied: '+title);
			}).catch(function(){window.prompt('Copy link:',url)});
		}else{window.prompt('Copy link:',url)}
	});
});
function showToast(msg){
	var t=document.createElement('div');
	t.style.cssText='position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--tg-theme-button-color,#0ea5e9);color:var(--tg-theme-button-text-color,#fff);padding:10px 20px;border-radius:10px;font-size:13px;z-index:999;animation:fadeIn .2s;max-width:80%;text-align:center';
	t.textContent=msg;
	document.body.appendChild(t);
	setTimeout(function(){t.style.opacity='0';t.style.transition='opacity .3s';setTimeout(function(){t.remove()},300)},2000);
}
})();
</script>
</body></html>`);
}

function escHtml(s: string): string {
	return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
