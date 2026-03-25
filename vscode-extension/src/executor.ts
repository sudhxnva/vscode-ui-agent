import { CommandRequest, CommandResult } from './types';

// Stub implementation — full rename execution logic implemented in Phase 3
export async function executeCommand(req: CommandRequest): Promise<CommandResult> {
    return {
        success: false,
        error: 'Executor not yet implemented — coming in Phase 3',
    };
}
