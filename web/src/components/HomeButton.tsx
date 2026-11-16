import { Link, useLocation } from "react-router-dom";

/** Where an instructor preview link came from, passed as router state so Home can go back there. */
export interface PreviewFrom {
  from?: string;
}

/**
 * The Home button on every game page. On /play it goes to the game picker; on an instructor
 * preview it goes back to the instructor page that opened the preview (or the library).
 * The game in progress is saved per game data entry, so coming back resumes it.
 */
export default function HomeButton({ className = "" }: { className?: string }) {
  const location = useLocation();
  const preview = location.pathname.startsWith("/instructor/preview/");
  const from = (location.state as PreviewFrom | null)?.from;
  const to = preview ? (from?.startsWith("/instructor") ? from : "/instructor") : "/";
  return (
    <Link className={`home-button ${className}`.trim()} to={to} title={preview ? "Back to the instructor pages" : "Back to the list of games"}>
      <span aria-hidden>🏠</span> {preview ? "Back to instructor" : "Home"}
    </Link>
  );
}
