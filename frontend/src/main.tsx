import { createRoot } from "react-dom/client";
import { Account } from "./Account";
import { Scorecard } from "./Scorecard";
import { DeliveryFeed } from "./DeliveryFeed";
import "./styles.css";

function App() {
  return (
    <>
      <header className="masthead"><div className="frame"><h1>Krikbuzz <span>Live</span></h1></div></header>
      <main className="frame layout"><Scorecard /><Account /><DeliveryFeed /></main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
