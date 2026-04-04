import Shell from "@/components/Shell";
import BuyBoxClient from "./BuyBoxClient";

export const metadata = { title: "Buy Box Locations - Bearing Price Monitor" };

export default function BuyBoxPage() {
  return (
    <Shell
      title="Buy Box Location Tracker"
      subtitle="Compare Chennai, Delhi, and Mumbai Buy Box winners, switches, and price moves"
    >
      <BuyBoxClient />
    </Shell>
  );
}
