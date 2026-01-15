/**
 * Property Test: Token Status Computation
 * Feature: gemini-oauth-credential, Property 8: Token Status Computation
 * Validates: Requirements 4.2
 *
 * For any OAuth credential with known expiration time, the computed token_status SHALL be:
 * - "valid" if expiration > current_time + 5 minutes
 * - "expiring" if current_time < expiration <= current_time + 5 minutes
 * - "expired" if expiration <= current_time
 * - "unknown" if expiration is undefined
 */

import { describe, it, expect } from 'vitest'
import fc from 'fast-check'
import { computeTokenStatus, type TokenStatus } from '../credential'

const FIVE_MINUTES = 5 * 60 // 5 minutes in seconds

describe('Property 8: Token Status Computation', () => {
  /**
   * Property: For any expiration time > current_time + 5 minutes, status should be "valid"
   */
  it('should return "valid" when expiration is more than 5 minutes in the future', () => {
    fc.assert(
      fc.property(
        // Generate a current time (reasonable Unix timestamp range)
        fc.integer({ min: 1000000000, max: 2000000000 }),
        // Generate an offset greater than 5 minutes (in seconds)
        fc.integer({ min: FIVE_MINUTES + 1, max: FIVE_MINUTES + 86400 }), // up to 1 day ahead
        (currentTime, offset) => {
          const expiresAt = currentTime + offset

          const status = computeTokenStatus(expiresAt, currentTime)

          expect(status).toBe('valid')
          return status === 'valid'
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: For any expiration time where current_time < expiration <= current_time + 5 minutes, status should be "expiring"
   */
  it('should return "expiring" when expiration is within 5 minutes', () => {
    fc.assert(
      fc.property(
        // Generate a current time
        fc.integer({ min: 1000000000, max: 2000000000 }),
        // Generate an offset between 1 second and 5 minutes (inclusive)
        fc.integer({ min: 1, max: FIVE_MINUTES }),
        (currentTime, offset) => {
          const expiresAt = currentTime + offset

          const status = computeTokenStatus(expiresAt, currentTime)

          expect(status).toBe('expiring')
          return status === 'expiring'
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: For any expiration time <= current_time, status should be "expired"
   */
  it('should return "expired" when expiration is at or before current time', () => {
    fc.assert(
      fc.property(
        // Generate a current time
        fc.integer({ min: 1000000000, max: 2000000000 }),
        // Generate an offset of 0 or negative (expired)
        fc.integer({ min: -86400, max: 0 }), // up to 1 day in the past
        (currentTime, offset) => {
          const expiresAt = currentTime + offset

          const status = computeTokenStatus(expiresAt, currentTime)

          expect(status).toBe('expired')
          return status === 'expired'
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: For undefined expiration, status should be "unknown"
   */
  it('should return "unknown" when expiration is undefined', () => {
    fc.assert(
      fc.property(
        // Generate any current time
        fc.integer({ min: 1000000000, max: 2000000000 }),
        (currentTime) => {
          const status = computeTokenStatus(undefined, currentTime)

          expect(status).toBe('unknown')
          return status === 'unknown'
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Token status categories are mutually exclusive and exhaustive
   * For any expiration time and current time, exactly one status should be returned
   */
  it('should return exactly one valid status for any input', () => {
    const validStatuses: TokenStatus[] = ['valid', 'expiring', 'expired', 'unknown']

    fc.assert(
      fc.property(
        // Generate optional expiration time
        fc.option(fc.integer({ min: 0, max: 3000000000 }), { nil: undefined }),
        // Generate current time
        fc.integer({ min: 1000000000, max: 2000000000 }),
        (expiresAt, currentTime) => {
          const status = computeTokenStatus(expiresAt, currentTime)

          // Status should be one of the valid statuses
          expect(validStatuses).toContain(status)
          return validStatuses.includes(status)
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Status transitions are monotonic with time
   * As current time increases, status can only transition: valid -> expiring -> expired
   */
  it('should have monotonic status transitions as time progresses', () => {
    const statusOrder: Record<TokenStatus, number> = {
      valid: 0,
      expiring: 1,
      expired: 2,
      unknown: -1 // unknown is special case
    }

    fc.assert(
      fc.property(
        // Generate a fixed expiration time
        fc.integer({ min: 1000000000, max: 2000000000 }),
        // Generate two current times where time2 > time1
        fc.integer({ min: 0, max: 1000000 }),
        fc.integer({ min: 1, max: 1000000 }),
        (expiresAt, baseTime, timeDelta) => {
          const time1 = expiresAt - 600 + baseTime // Start from 10 minutes before expiration
          const time2 = time1 + timeDelta

          const status1 = computeTokenStatus(expiresAt, time1)
          const status2 = computeTokenStatus(expiresAt, time2)

          // Status should not go backwards (valid -> expiring -> expired)
          expect(statusOrder[status2]).toBeGreaterThanOrEqual(statusOrder[status1])
          return statusOrder[status2] >= statusOrder[status1]
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Boundary condition - exactly at 5 minute mark should be "expiring"
   */
  it('should return "expiring" at exactly 5 minutes before expiration', () => {
    fc.assert(
      fc.property(
        // Generate a current time
        fc.integer({ min: 1000000000, max: 2000000000 }),
        (currentTime) => {
          const expiresAt = currentTime + FIVE_MINUTES // Exactly 5 minutes from now

          const status = computeTokenStatus(expiresAt, currentTime)

          expect(status).toBe('expiring')
          return status === 'expiring'
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Boundary condition - exactly at expiration time should be "expired"
   */
  it('should return "expired" at exactly the expiration time', () => {
    fc.assert(
      fc.property(
        // Generate a time that is both current and expiration
        fc.integer({ min: 1000000000, max: 2000000000 }),
        (time) => {
          const status = computeTokenStatus(time, time)

          expect(status).toBe('expired')
          return status === 'expired'
        }
      ),
      { numRuns: 100 }
    )
  })
})
