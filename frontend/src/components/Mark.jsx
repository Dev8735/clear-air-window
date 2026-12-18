// Each verdict has its own shape, so it still reads without colour.
const SHAPES = {
  go: <><circle cx="10" cy="10" r="9" /><path d="M5.8 10.4l2.9 2.9 5.6-6" /></>,
  light: <><path className="body" d="M10 .8 19.2 10 10 19.2.8 10z" /><path d="M6.4 10h7.2" /></>,
  skip: <><rect x="1.5" y="1.5" width="17" height="17" rx="2.5" /><path d="M6.5 6.5l7 7m0-7l-7 7" /></>,
};

export default function Mark({ label, size = 20 }) {
  if (!SHAPES[label]) return null;
  return (
    <svg className={`mark mark-${label}`} width={size} height={size} viewBox="0 0 20 20" aria-hidden="true">
      {SHAPES[label]}
    </svg>
  );
}
