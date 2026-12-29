import { useEffect, useState } from 'react';
import QRCode from 'qrcode';

// A QR code for the shop's menu page, to download or print as a table tent.
export default function MenuQr({ url, shop }) {
  const [src, setSrc] = useState('');
  useEffect(() => {
    QRCode.toDataURL(url, { margin: 2, width: 800, errorCorrectionLevel: 'M' }).then(setSrc).catch(() => setSrc(''));
  }, [url]);

  const printTent = () => {
    const w = window.open('', '_blank', 'width=700,height=900');
    if (!w) return;
    const doc = w.document;
    doc.title = `${shop} menu QR`;
    const style = doc.createElement('style');
    style.textContent = `body{font-family:system-ui,sans-serif;text-align:center;margin:0}
      .card{height:50vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px}
      .flip{transform:rotate(180deg);border-bottom:1px dashed #bbb}
      img{width:46mm;height:46mm} h1{font-size:22pt;margin:0} p{margin:0;font-size:13pt;color:#444}`;
    doc.head.appendChild(style);
    for (const flip of [true, false]) {
      const card = doc.createElement('div');
      card.className = flip ? 'card flip' : 'card';
      const h = doc.createElement('h1'); h.textContent = shop;
      const img = doc.createElement('img'); img.src = src; img.alt = '';
      const p = doc.createElement('p'); p.textContent = 'Scan for today’s menu and allergens';
      card.append(h, img, p);
      doc.body.appendChild(card);
    }
    setTimeout(() => w.print(), 300);
  };

  return (
    <section className="bg-white border border-line rounded-card p-4 flex flex-col sm:flex-row gap-4 items-start">
      {src ? <img src={src} alt="QR code for your menu page" className="w-40 h-40 border border-line rounded-lg" /> : <div className="w-40 h-40" />}
      <div className="flex-1 space-y-2">
        <h2 className="font-bold">A QR code for your menu</h2>
        <p className="text-sm text-ink-soft">
          Opens your menu page on a phone, with the allergen filter. Put it on the counter, a table tent or the door.
          Your screens can show it too, in the corner (Screens → a screen → QR code).
        </p>
        <div className="flex flex-wrap gap-2">
          <a className="btn btn-ghost" href={src} download="menu-qr.png">Download</a>
          <button type="button" className="btn btn-ghost" onClick={printTent} disabled={!src}>Print a table tent</button>
        </div>
      </div>
    </section>
  );
}
