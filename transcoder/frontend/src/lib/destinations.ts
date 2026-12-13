/**
 * The output destinations this environment allows (from /api/health). By default VOD may go
 * to a server directory (LOCAL) or S3, and Live to a server directory, S3 or MediaPackage.
 */

import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { api } from '../api/client'

const FALLBACK = { vod: ['LOCAL', 'S3'], live: ['LOCAL', 'S3', 'MEDIAPACKAGE'] }

export function useAllowedDestinations(kind: 'vod' | 'live'): string[] {
  const health = useQuery({ queryKey: ['health'], queryFn: api.health, staleTime: 60_000 })
  const ui = health.data?.ui
  if (!ui) return health.isLoading ? [] : FALLBACK[kind]
  return kind === 'vod' ? ui.vod_destinations : ui.live_destinations
}

/** Moves a form off a destination this environment does not allow. */
export function useKeepDestinationAllowed(
  allowed: string[],
  current: string,
  set: (dest: string) => void,
): void {
  useEffect(() => {
    if (allowed.length && !allowed.includes(current)) set(allowed[0])
  }, [allowed, current, set])
}
