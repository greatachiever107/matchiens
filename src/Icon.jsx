// Renders one of the supplied Matchiens SVG icons (public/icons/*.svg) in the current text colour.
// A CSS mask is used because an <img> cannot inherit currentColor.
export default function Icon({ name, size = 20, className = '' }) {
  const url = `url(/icons/${name}.svg)`;
  return (
    <span
      className={`icon ${className}`}
      aria-hidden="true"
      style={{ width: size, height: size, WebkitMaskImage: url, maskImage: url }}
    />
  );
}
