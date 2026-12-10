import BookingPage from "../BookingPage";
import MarketingPage from "./MarketingPage";

export default function HomePage() {
  const params = new URLSearchParams(window.location.search);
  return params.get("barbearia") ? <BookingPage /> : <MarketingPage />;
}
