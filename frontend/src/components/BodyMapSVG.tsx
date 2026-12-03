interface BodyMapSVGProps {
  selectedRegion: string | null;
  onSelectRegion: (region: string | null) => void;
}

const REGIONS = [
  { id: 'head', label: 'Head' },
  { id: 'throat', label: 'Throat / Neck' },
  { id: 'chest', label: 'Chest' },
  { id: 'abdomen', label: 'Abdomen / Stomach' },
  { id: 'pelvis', label: 'Pelvis / Urinary' },
  { id: 'arms', label: 'Arms / Shoulders' },
  { id: 'back', label: 'Back' },
  { id: 'legs', label: 'Legs / Joints' },
];

export function BodyMapSVG({ selectedRegion, onSelectRegion }: BodyMapSVGProps) {
  const toggle = (id: string) => {
    onSelectRegion(selectedRegion === id ? null : id);
  };

  const regionFill = (id: string) =>
    selectedRegion === id
      ? 'fill-teal-500 stroke-teal-700 dark:fill-teal-500 dark:stroke-teal-200'
      : 'fill-slate-200 hover:fill-teal-200 stroke-slate-400 dark:fill-slate-700 dark:hover:fill-teal-800 dark:stroke-slate-500';

  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-800/40">
      <div className="flex items-center justify-between gap-2 mb-3">
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-700 dark:text-slate-200">
            Interactive Body Map (Optional)
          </h3>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            Tap or select where discomfort is located
          </p>
        </div>
        {selectedRegion && (
          <button
            type="button"
            onClick={() => onSelectRegion(null)}
            className="text-xs font-medium text-teal-700 hover:underline dark:text-teal-300"
          >
            Clear ({selectedRegion})
          </button>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-[160px_1fr] items-center">
        <svg
          viewBox="0 0 180 280"
          className="mx-auto h-52 w-36 select-none"
          role="img"
          aria-label="Interactive human body diagram"
        >
          {/* Head */}
          <circle
            cx="90"
            cy="32"
            r="22"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Head"
            aria-pressed={selectedRegion === 'head'}
            onClick={() => toggle('head')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('head'))}
            className={`cursor-pointer transition ${regionFill('head')}`}
          />
          {/* Throat / Neck */}
          <rect
            x="78"
            y="56"
            width="24"
            height="18"
            rx="6"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Throat or Neck"
            aria-pressed={selectedRegion === 'throat'}
            onClick={() => toggle('throat')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('throat'))}
            className={`cursor-pointer transition ${regionFill('throat')}`}
          />
          {/* Chest */}
          <rect
            x="56"
            y="76"
            width="68"
            height="42"
            rx="10"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Chest"
            aria-pressed={selectedRegion === 'chest'}
            onClick={() => toggle('chest')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('chest'))}
            className={`cursor-pointer transition ${regionFill('chest')}`}
          />
          {/* Abdomen */}
          <rect
            x="58"
            y="120"
            width="64"
            height="38"
            rx="8"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Abdomen"
            aria-pressed={selectedRegion === 'abdomen'}
            onClick={() => toggle('abdomen')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('abdomen'))}
            className={`cursor-pointer transition ${regionFill('abdomen')}`}
          />
          {/* Pelvis */}
          <rect
            x="60"
            y="160"
            width="60"
            height="24"
            rx="8"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Pelvis"
            aria-pressed={selectedRegion === 'pelvis'}
            onClick={() => toggle('pelvis')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('pelvis'))}
            className={`cursor-pointer transition ${regionFill('pelvis')}`}
          />
          {/* Left & Right Arms */}
          <rect
            x="28"
            y="78"
            width="24"
            height="78"
            rx="10"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Left Arm"
            aria-pressed={selectedRegion === 'arms'}
            onClick={() => toggle('arms')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('arms'))}
            className={`cursor-pointer transition ${regionFill('arms')}`}
          />
          <rect
            x="128"
            y="78"
            width="24"
            height="78"
            rx="10"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Right Arm"
            aria-pressed={selectedRegion === 'arms'}
            onClick={() => toggle('arms')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('arms'))}
            className={`cursor-pointer transition ${regionFill('arms')}`}
          />
          {/* Legs */}
          <rect
            x="60"
            y="188"
            width="26"
            height="80"
            rx="10"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Left Leg"
            aria-pressed={selectedRegion === 'legs'}
            onClick={() => toggle('legs')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('legs'))}
            className={`cursor-pointer transition ${regionFill('legs')}`}
          />
          <rect
            x="94"
            y="188"
            width="26"
            height="80"
            rx="10"
            strokeWidth="2"
            tabIndex={0}
            role="button"
            aria-label="Select Right Leg"
            aria-pressed={selectedRegion === 'legs'}
            onClick={() => toggle('legs')}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), toggle('legs'))}
            className={`cursor-pointer transition ${regionFill('legs')}`}
          />
        </svg>

        <div className="flex flex-wrap gap-2">
          {REGIONS.map((region) => {
            const active = selectedRegion === region.id;
            return (
              <button
                key={region.id}
                type="button"
                aria-pressed={active}
                onClick={() => toggle(region.id)}
                className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 ${
                  active
                    ? 'border-teal-600 bg-teal-600 text-white'
                    : 'border-slate-200 bg-white text-slate-700 hover:border-teal-400 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                }`}
              >
                {region.label}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
