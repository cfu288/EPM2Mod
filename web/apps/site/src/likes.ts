import { useState } from 'react'

/** The localStorage key of the liked film simulations. */
const LIKES = 'epm2mod-liked-films'

function readLikes(): string[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(LIKES) ?? '[]')
    return Array.isArray(value) ? value.filter((id): id is string => typeof id === 'string') : []
  } catch {
    return []
  }
}

function saveLikes(ids: readonly string[]) {
  try {
    localStorage.setItem(LIKES, JSON.stringify(ids))
  } catch {
    // private mode or blocked storage: the likes last until the page closes
  }
}

/** The ids of the liked film simulations, and a function that likes or unlikes one. */
export function useLikes(): [string[], (id: string) => void] {
  const [liked, setLiked] = useState(readLikes)
  const toggle = (id: string) => {
    const next = liked.includes(id) ? liked.filter((x) => x !== id) : [...liked, id]
    setLiked(next)
    saveLikes(next)
  }
  return [liked, toggle]
}
