import { Suspense } from "react";
import type { Metadata } from "next";
import { Workspace } from "@/components/workspace";

export const metadata: Metadata = { title: "Analysis workspace" };

export default function Page() {
  return <Suspense fallback={<main className="page-content"><h1>Analysis workspace</h1></main>}><Workspace /></Suspense>;
}
