import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, useSession } from "../api/client";
import { useSystem } from "../api/hooks";
import type { Token } from "../api/types";
import { Button, Field, Problem } from "../components/ui";

export function Login() {
  const [fresh, setFresh] = useState(false);
  const enter = useSession((s) => s.enter);
  const { data: system } = useSystem();
  const send = useMutation({ mutationFn: (body: object) => api.post<Token>(fresh ? "/auth/register" : "/auth/login", body), onSuccess: enter });
  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-blue-dark p-12 text-white lg:flex">
        <p className="flex items-center gap-2.5 text-lg font-semibold"><img src="/icon.svg" alt="" className="size-8" />Exterior Architect</p>
        <Facade />
        <p className="max-w-md text-xl leading-relaxed">From floor plan to exterior, with every wall and window kept where you drew it.</p>
      </section>
      <section className="grid place-items-center p-6">
        <form
          className="w-full max-w-sm space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            const { name, email, password } = Object.fromEntries(new FormData(e.currentTarget));
            send.mutate(fresh ? { name, email, password } : { email, password });
          }}
        >
          <h1 className="text-2xl font-semibold">{fresh ? "Create an account" : "Log in"}</h1>
          <Problem error={send.error} />
          {fresh && <Field label="Name" name="name" autoComplete="name" required maxLength={120} />}
          <Field label="Email address" name="email" type="email" autoComplete="email" required />
          <Field label="Password" name="password" type="password" autoComplete={fresh ? "new-password" : "current-password"} required minLength={fresh ? 10 : undefined} hint={fresh ? "At least 10 characters" : undefined} />
          <Button type="submit" tone="main" className="w-full" busy={send.isPending}>{fresh ? "Create account" : "Log in"}</Button>
          {system?.allow_registration && (
            <Button tone="quiet" className="w-full" onClick={() => { setFresh(!fresh); send.reset(); }}>{fresh ? "I already have an account" : "Create an account"}</Button>
          )}
        </form>
      </section>
    </main>
  );
}

/** A small line elevation, drawn the way the product draws them. */
function Facade() {
  const windows = [60, 150, 330, 420];
  return (
    <svg viewBox="0 0 520 300" className="w-full max-w-xl" fill="none" stroke="#9cc4de" strokeWidth="1.5" aria-hidden>
      <path d="M10 280H510M40 280V60H480V280M40 170H480M28 60H492V44H28Z" />
      {windows.flatMap((x) => [85, 195].map((y) => <path key={`${x}${y}`} d={`M${x} ${y}h50v52h-50zM${x + 25} ${y}v52M${x - 6} ${y - 7}h62`} />))}
      <path d="M232 280V188h56v92M224 280V180h72v100M232 85h56v52h-56zM260 85v52" />
      <path strokeDasharray="4 5" d="M40 20V36M480 20V36M40 28H480" />
    </svg>
  );
}
