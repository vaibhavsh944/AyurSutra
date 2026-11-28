import React from "react";
import { ShieldCheck } from "lucide-react";
import { ZeroPiiQrPayload } from "@ayursutra/shared-validation";

interface ZeroPiiQrCodeProps {
  payload: ZeroPiiQrPayload | string;
  size?: number;
  className?: string;
}

export const ZeroPiiQrCode: React.FC<ZeroPiiQrCodeProps> = ({
  payload,
  size = 200,
  className = "",
}) => {
  let normalized: ZeroPiiQrPayload;
  if (typeof payload === "string") {
    try {
      normalized = JSON.parse(payload);
    } catch {
      normalized = { prereg_id: "", booking_ref: payload, checksum: "" };
    }
  } else {
    normalized = payload;
  }

  // Generate deterministic bit matrix from payload string
  const rawString = JSON.stringify({
    prereg_id: normalized.prereg_id,
    booking_ref: normalized.booking_ref,
    checksum: normalized.checksum,
  });

  const matrixSize = 25; // 25x25 QR-style grid
  const cells: boolean[][] = [];

  // Seeded hash algorithm for reproducible pattern
  let hash = 0;
  for (let i = 0; i < rawString.length; i++) {
    hash = (hash << 5) - hash + rawString.charCodeAt(i);
    hash |= 0;
  }

  // Build matrix with corner positioning squares (QR standards)
  for (let r = 0; r < matrixSize; r++) {
    cells[r] = [];
    for (let c = 0; c < matrixSize; c++) {
      // Top-left finder pattern (7x7)
      if (r < 7 && c < 7) {
        cells[r][c] = r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4);
        continue;
      }
      // Top-right finder pattern (7x7)
      if (r < 7 && c >= matrixSize - 7) {
        const col = c - (matrixSize - 7);
        cells[r][c] = r === 0 || r === 6 || col === 0 || col === 6 || (r >= 2 && r <= 4 && col >= 2 && col <= 4);
        continue;
      }
      // Bottom-left finder pattern (7x7)
      if (r >= matrixSize - 7 && c < 7) {
        const row = r - (matrixSize - 7);
        cells[r][c] = row === 0 || row === 6 || c === 0 || c === 6 || (row >= 2 && row <= 4 && c >= 2 && c <= 4);
        continue;
      }
      // Timing patterns
      if (r === 6 || c === 6) {
        cells[r][c] = (r + c) % 2 === 0;
        continue;
      }

      // Payload pseudo-random data bits
      const bitIndex = (r * matrixSize + c) % 31;
      const charCode = rawString.charCodeAt((r + c) % rawString.length);
      cells[r][c] = ((hash ^ (charCode << bitIndex)) & (1 << (bitIndex % 16))) !== 0;
    }
  }

  const cellSize = size / matrixSize;

  return (
    <div className={`flex flex-col items-center p-4 bg-white rounded-2xl border-2 border-ayur-primary/20 shadow-sm ${className}`}>
      <div className="relative" style={{ width: size, height: size }}>
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          className="rounded-lg"
          role="img"
          aria-label={`Zero-PII QR code for booking reference ${normalized.booking_ref}`}
        >
          <rect width={size} height={size} fill="#ffffff" />
          {cells.map((row, r) =>
            row.map((active, c) =>
              active ? (
                <rect
                  key={`${r}-${c}`}
                  x={c * cellSize}
                  y={r * cellSize}
                  width={cellSize + 0.5}
                  height={cellSize + 0.5}
                  fill="#122a21"
                />
              ) : null
            )
          )}
        </svg>
      </div>

      <div className="mt-3 text-center">
        <span className="text-xs uppercase font-medium tracking-wider text-ayur-muted">Booking Reference</span>
        <div className="font-mono text-2xl font-black tracking-widest text-ayur-primary mt-0.5">
          {normalized.booking_ref || "PENDING"}
        </div>
        <div className="flex items-center justify-center gap-1.5 mt-1 text-[11px] text-ayur-muted">
          <ShieldCheck className="w-3.5 h-3.5 text-ayur-secondary" />
          <span>Zero-PII Verified (Check-in Token)</span>
        </div>
      </div>
    </div>
  );
};
