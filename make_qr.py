"""Write the QR code for radio.errata.page/tv into site/tv.html and site/qr-tv.svg (needs: pip install qrcode)."""
import re, qrcode, qrcode.image.svg
URL = 'https://radio.errata.page/tv'
q = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M,
                  image_factory=qrcode.image.svg.SvgPathImage)
q.add_data(URL); q.make(fit=True)
svg = q.make_image().to_string(encoding='unicode')
path = re.search(r' d="([^"]+)"', svg).group(1)
n = re.search(r'viewBox="0 0 (\d+) \d+"', svg).group(1)
inline = (f'<svg class="qr" viewBox="0 0 {n} {n}" role="img" aria-label="QR code: {URL}">'
          f'<rect width="{n}" height="{n}" fill="#fff"/><path d="{path}" fill="#111"/></svg>')
open('site/qr-tv.svg', 'w').write(inline.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" ', 1))
html = open('site/tv.html').read()
html = re.sub(r'<!--QR-->.*?<!--/QR-->', '<!--QR-->' + inline + '<!--/QR-->', html, flags=re.S)
open('site/tv.html', 'w').write(html)
print('ok', n, 'modules')
