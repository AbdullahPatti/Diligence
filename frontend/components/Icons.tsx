// A few hand-drawn line icons, so we don't need an icon library.
const base = { width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };

export const Plus = () => <svg {...base}><path d="M12 5v14M5 12h14" /></svg>;
export const Send = () => <svg {...base}><path d="M5 12h14M13 6l6 6-6 6" /></svg>;
export const Check = () => <svg {...base} width={14} height={14} strokeWidth={2.5}><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>;
export const Cross = () => <svg {...base} width={14} height={14} strokeWidth={2.5}><path d="M6 6l12 12M18 6L6 18" /></svg>;
export const Bell = () => <svg {...base} width={16} height={16}><path d="M6 8a6 6 0 1112 0c0 7 3 8 3 8H3s3-1 3-8M10 20a2 2 0 004 0" /></svg>;
export const Menu = () => <svg {...base}><path d="M4 7h16M4 12h16M4 17h16" /></svg>;
export const Back = () => <svg {...base} width={15} height={15}><path d="M15 6l-6 6 6 6" /></svg>;
export const Chevron = ({ open }: { open: boolean }) => (
  <svg {...base} width={13} height={13} style={{ transform: open ? "rotate(90deg)" : "none", transition: "transform .15s" }}><path d="M9 6l6 6-6 6" /></svg>
);
export const Shield = () => <svg {...base} width={14} height={14}><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" /><path d="M8.5 12l2.5 2.5 4.5-5" /></svg>;
