"use client";
import { useState } from "react";
import { usePathname } from "next/navigation";
import { useEffect } from "react";
import Sidebar from "./Sidebar";
import { Menu } from "./Icons";

export default function Shell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const path = usePathname();
  useEffect(() => setOpen(false), [path]);
  return (
    <div className="shell">
      <button className="menu-btn" aria-label="Open menu" onClick={() => setOpen(!open)}><Menu /></button>
      <Sidebar open={open} />
      <main className="main">{children}</main>
    </div>
  );
}
