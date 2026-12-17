import { useId } from "react";

export function SharingChoice({
  value,
  onChange,
  pdfAllowed = false,
  onPdfChange,
  zh,
}: {
  value: "private" | "bibliography";
  onChange: (value: "private" | "bibliography") => void;
  pdfAllowed?: boolean;
  onPdfChange: (allowed: boolean) => void;
  zh: boolean;
}) {
  const id = useId();
  return (
    <fieldset className="thesis-sharing" aria-describedby={id + "-hint"}>
      <legend>{zh ? "是否公開書目" : "Bibliography visibility"}</legend>
      <label>
        <input
          type="radio"
          name={id}
          value="private"
          checked={value === "private"}
          onChange={() => onChange("private")}
        />
        <span>{zh ? "不公開" : "Keep private"}</span>
      </label>
      <label>
        <input
          type="radio"
          name={id}
          value="bibliography"
          checked={value === "bibliography"}
          onChange={() => onChange("bibliography")}
        />
        <span>
          {zh
            ? "我同意在來賓論文頁公開書目"
            : "I agree to list my bibliography on the public Publications page"}
        </span>
      </label>
      <label>
        <input
          type="checkbox"
          checked={value === "bibliography" && pdfAllowed}
          disabled={value !== "bibliography"}
          onChange={(event) => onPdfChange(event.target.checked)}
        />
        <span>
          {zh
            ? "另外同意公開這一份 PDF 全文"
            : "I separately agree to publish this PDF in full"}
        </span>
      </label>
      <p id={id + "-hint"}>
        {zh
          ? "書目與 PDF 分開同意，預設皆不公開。公開書目只含題目、作者、學位與完成日期；備註保持私人。若要公開全文，請先同意書目並另外勾選 PDF。雲端儲存尚未連接，目前只儲存公開意願，PDF 不會上傳或發布。"
          : "Bibliography and PDF permissions are separate and off by default. Bibliography contains only title, author, degree and completion date; notes stay private. To share the full text, allow its bibliography and separately select PDF consent. Cloud storage is not connected: this saves your preference and does not upload or publish the PDF."}
      </p>
    </fieldset>
  );
}
