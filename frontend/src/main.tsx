import React from "react";
import ReactDOM from "react-dom/client";
import "tdesign-react/es/style/index.css";
import "./styles.css";
import { DedupPage } from "./pages/DedupPage";
import { mockGroupList } from "./mock/data";

// Allow a preset group for standalone snapshots, e.g. ?group=grp-level1
const params = new URLSearchParams(window.location.search);
const initialGroupId = params.get("group");

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <DedupPage data={mockGroupList} initialGroupId={initialGroupId} />
  </React.StrictMode>,
);
