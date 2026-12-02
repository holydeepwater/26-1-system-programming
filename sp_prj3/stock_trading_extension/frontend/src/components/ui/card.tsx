import type { ReactNode } from "react";
import { cn } from "../../lib/utils";
export function Card({children,className,title,description,action}:{children:ReactNode;className?:string;title?:string;description?:string;action?:ReactNode}) { return <section className={cn("rounded-xl border border-border bg-white p-5 shadow-sm",className)}>{(title||action)&&<header className="card-header"><div>{title&&<h2>{title}</h2>}{description&&<p className="muted">{description}</p>}</div>{action}</header>}{children}</section>; }
