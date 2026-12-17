/** Defined by Vite, never by a browser-local role or token flag. */
declare const __QEL_PRIVATE_LAB_BUILD__: boolean;

/** True only in a Vite development server, never production/private builds or preview. */
declare const __QEL_LOCAL_LAB_PREVIEW__: boolean;

/** Owner-authorized open teaching preview; does not authorize backend member APIs. */
declare const __QEL_SITE_REVIEW_BUILD__: boolean;
