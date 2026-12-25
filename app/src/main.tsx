import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Compact } from "./Compact";
import { Dashboard } from "./Dashboard";
import { LookProvider } from "./look";
import { windowName } from "./shell";
import "./styles.css";
import { AssistantContext, useAssistantConnection } from "./useAssistant";

const name = windowName();
document.documentElement.dataset.window = name;

function App() {
  const assistant = useAssistantConnection();
  return (
    <AssistantContext value={assistant}>
      <LookProvider>{name === "compact" ? <Compact /> : <Dashboard />}</LookProvider>
    </AssistantContext>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
