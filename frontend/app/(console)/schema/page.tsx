import { Suspense } from "react";
import type { Metadata } from "next";
import { Explorer } from "@/components/explorer";
export const metadata: Metadata = { title: "Database explorer" };
export default function Page() { return <Suspense><Explorer /></Suspense>; }
