import { useMutation } from "@tanstack/react-query";

import { getApi } from "./client";
import { call } from "./errors";

/** As much of an address as the API takes. */
const LONGEST = 500;

/** Tells whoever looks after the app what's wrong or missing. Where it happened goes along,
 * because people rarely think of saying so. */
export function useSendMessage() {
  return useMutation({
    mutationFn: (message: string) =>
      call(
        getApi().POST("/messages", {
          body: {
            message,
            page: `${window.location.pathname}${window.location.search}`.slice(0, LONGEST),
            window: [window.innerWidth, window.innerHeight],
          },
        }),
      ),
  });
}
