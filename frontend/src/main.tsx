import { createRoot } from "react-dom/client";
import { Account } from "./Account";
import "./styles.css";

function App() {
  return (
    <>
      <header className="masthead"><div className="frame"><h1>Krikbuzz <span>Live</span></h1></div></header>
      <main className="frame layout"><Account /></main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
