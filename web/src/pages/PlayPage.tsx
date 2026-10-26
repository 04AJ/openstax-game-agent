import { useParams } from "react-router-dom";
import FoundersGame from "../FoundersGame";

/** /play/:gameDataId. Every library game runs on the Founders engine for now; other engines get their own UI later. */
export default function PlayPage() {
  const { gameDataId = "" } = useParams();
  return <FoundersGame key={gameDataId} gameDataId={gameDataId} />;
}
