import { authenticate } from "@/lib/server/auth-route";

export async function POST(request: Request) {
  return authenticate(request, "/auth/register");
}
