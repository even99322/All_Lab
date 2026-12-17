import { createElement, useCallback, useState } from "react";
import type { LocalFile } from "./types";
import { FilePreview } from "./files";
export function useFilePreview() {
  const [file, setFile] = useState<LocalFile | null>(null);
  const close = useCallback(() => setFile(null), []);
  return {
    preview: setFile,
    node: file
      ? createElement(FilePreview, { key: file.id, file, onClose: close })
      : null,
  };
}
