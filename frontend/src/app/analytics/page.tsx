import type { Metadata } from "next";
import { Analytics } from "@/components/Analytics";

export const metadata: Metadata = { title: "Analytics — ModelMate" };

export default function AnalyticsPage() {
  return <Analytics />;
}
