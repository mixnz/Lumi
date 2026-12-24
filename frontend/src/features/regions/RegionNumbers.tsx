import { capture } from "./captureController";
import { REGION_COLORS } from "./geometry";
import type { Region } from "./types";

/** One numbered button per region, in its colour: also reaches a region too small or covered to click. */
export function RegionNumbers({ regions, selected }: { regions: Region[]; selected: number }) {
  return (
    <div className="numbers">
      {regions.map((region, index) => {
        const color = REGION_COLORS[index % REGION_COLORS.length];
        return (
          <button
            key={index}
            type="button"
            className="num"
            aria-label={`Vùng ${index + 1}: ${region.name}`}
            aria-pressed={index === selected}
            title={region.name}
            style={{ color, borderColor: index === selected ? color : undefined }}
            onClick={() => capture.select(index)}
          >
            {index + 1}
          </button>
        );
      })}
    </div>
  );
}
