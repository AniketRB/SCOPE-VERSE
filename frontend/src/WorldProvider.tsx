import {useEffect,useState,useCallback,type ReactNode} from 'react'
import {api,post} from './api'
import {WorldContext,normalizeWorld,type World,type WorldPatch} from './world-state'
export default function WorldProvider({children}:{children:ReactNode}){
 const [world,setWorld]=useState<World|null>(null);const [error,setError]=useState('');const [studio,openStudio]=useState<string|null>(null)
 const reload=useCallback(()=>{setError('');api<World>('/api/world/').then(w=>setWorld(normalizeWorld(w)),e=>setError(e.message))},[])
 useEffect(()=>{let active=true;api<World>('/api/world/').then(w=>{if(active)setWorld(normalizeWorld(w))},e=>{if(active)setError(e.message)});return()=>{active=false}},[])
 const save=async(patch:WorldPatch)=>{const w=normalizeWorld(await post<World>('/api/world/',patch));setWorld(w);return w}
 return <WorldContext value={{world,error,save,reload,studio,openStudio}}>{children}</WorldContext>
}
