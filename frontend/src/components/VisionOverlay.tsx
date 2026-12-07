"use client";

/** Image + inspection overlay: bounding boxes, heatmap toggle, grid. */
import clsx from "clsx";
import { useState } from "react";

export function VisionOverlay({
  src,
  heatmapSrc,
  boxes,
  width,
  height,
  showBoxes = true,
  badge,
}: {
  src: string;
  heatmapSrc?: string | null;
  boxes?: { bbox: number[]; score: number }[];
  width?: number | null;
  height?: number | null;
  showBoxes?: boolean;
  badge?: React.ReactNode;
}) {
  const [mode, setMode] = useState<"boxes" | "heatmap" | "both">("boxes");

  return (
    <div>
      <div className="relative overflow-hidden rounded-md border border-edge bg-black">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt="Inspected part" className="block w-full" style={{ aspectRatio: width && height ? `${width}/${height}` : undefined }} />
        {heatmapSrc && (mode === "heatmap" || mode === "both") && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={heatmapSrc} alt="" aria-hidden className="pointer-events-none absolute inset-0 h-full w-full object-fill mix-blend-screen" style={{ opacity: mode === "heatmap" ? 0.75 : 0.5 }} />
        )}
        {showBoxes && mode !== "heatmap" &&
          (boxes ?? []).map((b, i) => (
            <div
              key={i}
              className="absolute border-2 border-coral/90"
              style={{
                left: `${b.bbox[0] * 100}%`,
                top: `${b.bbox[1] * 100}%`,
                width: `${b.bbox[2] * 100}%`,
                height: `${b.bbox[3] * 100}%`,
                boxShadow: "0 0 0 1px rgba(0,0,0,0.45)",
              }}
            >
              <span className="num absolute -top-5 left-0 whitespace-nowrap rounded-sm bg-coral px-1 py-0.5 text-[10px] font-semibold text-white">
                {(b.score * 100).toFixed(0)}%
              </span>
            </div>
          ))}
        {badge && <div className="absolute left-2 top-2">{badge}</div>}
        <div className="absolute bottom-2 right-2 flex gap-1 rounded border border-edge bg-black/70 p-1">
          {(["boxes", "heatmap", "both"] as const).map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={clsx("rounded px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide", mode === m ? "bg-teal text-graphite" : "text-slate-orbit hover:text-warm")}
              aria-pressed={mode === m}
            >
              {m}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
