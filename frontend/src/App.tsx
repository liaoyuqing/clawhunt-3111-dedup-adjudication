import React from "react";
import { DedupPage } from "./pages/DedupPage";
import { mockGroupList } from "./mock/data";

/** Top-level app shell; the router maps /data/imports/:id/duplicates here. */
export default function App(): React.ReactElement {
  return <DedupPage data={mockGroupList} />;
}
