# Security

## Report a problem

Please do not open a public issue. Use **Security → Report a vulnerability** on the GitHub page of this repository.
This is a personal project: there is one maintainer and no promised response time. Only the latest version is maintained.

## What Rosace protects against

| Threat | Answer |
|---|---|
| Another device reaches the app | The server listens on `127.0.0.1` only |
| A website you visit sends requests to it | Requests with a foreign `Host` or `Origin`, or that the browser marks as cross-site, are refused |
| A website shows the app in a hidden frame | `frame-ancestors 'none'` and `X-Frame-Options: DENY` |
| Injected scripts in the page | Content Security Policy; the page loads nothing from the internet |
| A model file that runs code | SHA-256 pinned in the source; only `weights_only=True` or safetensors; NumPy without pickle |
| A manipulated recording or playlist | FFmpeg may open four formats and local files only; time and length are limited |
| A link that leads elsewhere | The address is rebuilt from the 11 characters of the video; other sites are refused |
| A dishonest answer of the AI review | Treated as untrusted: every edit is checked, and the draft is never overwritten |
| Stolen ChatGPT tokens | Official sign-in with PKCE, `state` and `nonce`; tokens only in the Keychain, never in logs or the page |

**iPhone access** is a second, separate server. It is off by default and after every restart, listens on the private
address only, and knows a short list of reading routes. Pairing takes an eight-digit code that lasts five minutes, for
one use and five attempts. After that every request needs a random key of 256 bits, of which the Mac keeps a hash.

## Known limits

- **iPhone access is plain HTTP.** Somebody on the same network could listen in, or copy the key of a phone and read
  the library until that phone is removed. It is for home networks.
- **Other programs of the same user** on the Mac can reach the server and the files, as with any local app.
- **CVE-2026-137940 in Pillow 13.0.0** has no fixed version yet. It needs `ImageMath` and a prepared image. Rosace
  uses neither: it only draws and saves pictures of its own. (Checked on 2026-12-27.)

## How it is checked

`backend/tests/test_library.py`, `test_phone.py` and `test_review.py` test the rules above. Dependencies are checked with:

```bash
npm --prefix frontend audit
uv export --project backend --no-dev --no-emit-project -o /tmp/rosace.txt && uvx pip-audit -r /tmp/rosace.txt --disable-pip
```
