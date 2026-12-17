import { optimizePdfBytes } from "./compression";
import { asPdfError } from "./errors";

self.onmessage = async (
  event: MessageEvent<{ bytes: ArrayBuffer; optimizeImages?: boolean }>,
) => {
  try {
    const result = await optimizePdfBytes(new Uint8Array(event.data.bytes), {
      optimizeImages: event.data.optimizeImages === true,
      onProgress: (fraction) =>
        self.postMessage({ type: "progress", fraction }),
    });
    const output = result.bytes.slice().buffer;
    self.postMessage(
      { type: "result", bytes: output, report: result.report },
      { transfer: [output] },
    );
  } catch (error) {
    const reason = asPdfError(error);
    self.postMessage({
      type: "error",
      code: reason.code,
      message: reason.message,
    });
  }
};
