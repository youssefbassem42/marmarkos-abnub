import { useMutation, useQueryClient } from "@tanstack/react-query";

import { blogApi } from "../api";
import { blogKeys } from "../api/queryKeys";

/**
 * Remove a post for good.
 *
 * The post, its comments and the notifications about it are gone; the
 * way back is only the audit trail. The archive (the ordinary delete)
 * is the other way round.
 */
export function usePurgeBlogPost() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (postId: string) => blogApi.purgePost(postId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: blogKeys.posts() });
    },
  });
}
