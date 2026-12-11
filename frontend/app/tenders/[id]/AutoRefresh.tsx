"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

/** Re-reads the page data every few seconds so progress shows without a manual reload. */
export default function AutoRefresh({ everyMs = 10000 }: { everyMs?: number }) {
  const router = useRouter();
  useEffect(() => {
    const id = setInterval(() => router.refresh(), everyMs);
    return () => clearInterval(id);
  }, [router, everyMs]);
  return null;
}
