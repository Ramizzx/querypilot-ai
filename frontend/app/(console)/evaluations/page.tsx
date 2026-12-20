import type { Metadata } from "next";
import { EvaluationView } from "@/components/evaluation";
export const metadata: Metadata = { title: "Evaluation dashboard" };
export default function Page() { return <EvaluationView />; }
