export {};
declare global {
  interface Window {
    desktop?: {
      exportJournal(content: string): Promise<boolean>;
      openTextbook(url: string): Promise<void>;
    };
  }
}
