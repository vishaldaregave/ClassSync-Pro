import { BrowserRouter } from "react-router-dom";
import { AppRoutes } from "./router";
import GuideOverlay from "@/components/feature/GuideOverlay";
import AccountSync from "@/components/feature/AccountSync";
import { LiveCaptionProvider } from "@/hooks/LiveCaptionProvider";

function App() {
  return (
    <BrowserRouter basename={__BASE_PATH__}>
      <LiveCaptionProvider>
        <AppRoutes />
        <GuideOverlay />
        <AccountSync />
      </LiveCaptionProvider>
    </BrowserRouter>
  );
}

export default App;
