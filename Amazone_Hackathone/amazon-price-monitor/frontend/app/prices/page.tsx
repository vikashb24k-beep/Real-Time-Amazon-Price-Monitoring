import Shell from "@/components/Shell";
import PricesClient from "./PricesClient";

export const metadata = { title: "Competitor Intelligence - Bearing Price Monitor" };

export default function PricesPage() {
  return (
    <Shell
      title="Competitor Intelligence"
      subtitle="Live competitor comparison, historical trends, undercutting, and price-drop alerts"
    >
      <PricesClient />
    </Shell>
  );
}
