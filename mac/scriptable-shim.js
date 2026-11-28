// Minimal stand-ins for the Scriptable APIs that the shortcut's inline scripts use.
// Scriptable keeps a cookie store and sends a Safari user agent, and x.com rejects
// guest requests without both, so Request does the same for x.com and twitter.com.
const fs = require('fs')
const nodePath = require('path')
const jar = {}
const sameSite = url => /^https:\/\/([^/]+\.)?(x|twitter)\.com\//.test(url)
class Request {
	constructor(url) { this.url = url; this.method = 'GET'; this.headers = {}; this.body = undefined; this.timeoutInterval = 60 }
	async loadString() {
		const headers = { 'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15', ...this.headers }
		if (sameSite(this.url) && Object.keys(jar).length) headers.Cookie = Object.entries(jar).map(([k, v]) => k + '=' + v).join('; ')
		const r = await fetch(this.url, { method: this.method, headers, body: this.body, signal: AbortSignal.timeout(this.timeoutInterval * 1000) })
		const cookies = r.headers.getSetCookie().map(c => { const [nv] = c.split(';'); const i = nv.indexOf('='); return { name: nv.slice(0, i), value: nv.slice(i + 1) } })
		if (sameSite(this.url)) cookies.forEach(c => jar[c.name] = c.value)
		this.response = { statusCode: r.status, headers: Object.fromEntries(r.headers), cookies }
		return await r.text()
	}
	async loadJSON() { return JSON.parse(await this.loadString()) }
};
const FileManager = {
	local: () => ({
		documentsDirectory: () => { const d = process.env.HIRES_STATE_DIR; fs.mkdirSync(d, { recursive: true }); return d },
		joinPath: (a, b) => nodePath.join(a, b),
		fileExists: p => fs.existsSync(p),
		readString: p => fs.readFileSync(p, 'utf8'),
		writeString: (p, s) => fs.writeFileSync(p, s),
	}),
};
