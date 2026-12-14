import { useEffect, useRef, useState } from 'react';
import JsBarcode from 'jsbarcode';
import QRCode from 'qrcode';

export function Barcode({
  value,
  format = 'CODE128',
  height = 45,
  barWidth = 1.4,
  fontSize = 12,
}: {
  value: string;
  format?: string;
  height?: number;
  barWidth?: number;
  fontSize?: number;
}) {
  const ref = useRef<SVGSVGElement>(null);
  const [error, setError] = useState('');
  const [qr, setQR] = useState('');

  useEffect(() => {
    let canceled = false;
    setError('');
    setQR('');
    try {
      if (format === 'QR') {
        QRCode.toDataURL(value, { margin: 1, width: 180 })
          .then((s) => {
            if (!canceled) setQR(s);
          })
          .catch(() => setError('Invalid QR data'));
      } else if (ref.current) {
        JsBarcode(ref.current, value, {
          format,
          displayValue: true,
          height,
          fontSize,
          width: barWidth,
          margin: 0,
          background: '#fff',
          lineColor: '#111',
        });
      }
    } catch {
      setError(`Invalid ${format} barcode`);
    }
    return () => {
      canceled = true;
    };
  }, [value, format, height, barWidth, fontSize]);

  if (error) return <span className="barcode-error">{error}</span>;
  return format === 'QR' ? (
    <img src={qr || undefined} alt={`QR code ${value}`} className="qr-code" />
  ) : (
    <svg ref={ref} role="img" aria-label={`Barcode ${value}`} />
  );
}
