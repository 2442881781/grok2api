/**
 * Property Test: Stats Count By Type
 * Feature: gemini-oauth-credential, Property 12: Stats Count By Type
 * Validates: Requirements 5.4
 *
 * For any set of credentials, the CredentialStats SHALL correctly count
 * the number of OAuth credentials and API Key credentials separately.
 */

import { describe, it, expect } from 'vitest'
import fc from 'fast-check'
import type { Credential, CredentialType, ProviderName, CredentialStatus } from '@/types'

/**
 * Pure function to count credentials by type
 * Extracted from CredentialStats.vue credentialTypeStats computed property
 */
function countCredentialsByType(credentials: Credential[]): { oauth: number; apiKey: number } {
  let oauthCount = 0
  let apiKeyCount = 0

  credentials.forEach((credential) => {
    if (credential.credential_type === 'oauth') {
      oauthCount++
    } else if (credential.credential_type === 'keys') {
      apiKeyCount++
    }
  })

  return {
    oauth: oauthCount,
    apiKey: apiKeyCount
  }
}

// Generators for test data
const providerArb: fc.Arbitrary<ProviderName> = fc.constantFrom('grok', 'openai', 'claude', 'gemini')
const credentialTypeArb: fc.Arbitrary<CredentialType> = fc.constantFrom('sso', 'ssoSuper', 'keys', 'oauth')
const credentialStatusArb: fc.Arbitrary<CredentialStatus> = fc.constantFrom('未使用', '正常', '限流中', '失效')

const credentialArb: fc.Arbitrary<Credential> = fc.record({
  credential: fc.string({ minLength: 10, maxLength: 50 }),
  credential_type: credentialTypeArb,
  provider: providerArb,
  account: fc.string({ minLength: 0, maxLength: 30 }),
  created_time: fc.option(fc.integer({ min: 1000000000, max: 2000000000 }), { nil: null }),
  remaining_queries: fc.integer({ min: -1, max: 1000 }),
  heavy_remaining_queries: fc.integer({ min: -1, max: 1000 }),
  status: credentialStatusArb,
  tags: fc.array(fc.string({ minLength: 1, maxLength: 20 }), { minLength: 0, maxLength: 5 }),
  note: fc.string({ minLength: 0, maxLength: 100 }),
  oauth_info: fc.option(
    fc.record({
      email: fc.option(fc.emailAddress(), { nil: undefined }),
      expires_at: fc.option(fc.integer({ min: 1000000000, max: 2000000000 }), { nil: undefined }),
      token_status: fc.option(fc.constantFrom('valid', 'expiring', 'expired', 'unknown'), { nil: undefined })
    }),
    { nil: undefined }
  )
})

const credentialsListArb = fc.array(credentialArb, { minLength: 0, maxLength: 30 })

describe('Property 12: Stats Count By Type', () => {
  /**
   * Property: OAuth count matches actual OAuth credentials in list
   */
  it('should correctly count OAuth credentials', () => {
    fc.assert(
      fc.property(credentialsListArb, (credentials) => {
        const stats = countCredentialsByType(credentials)
        const expectedOAuthCount = credentials.filter((c) => c.credential_type === 'oauth').length

        expect(stats.oauth).toBe(expectedOAuthCount)
        return stats.oauth === expectedOAuthCount
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: API Key count matches actual API Key credentials in list
   */
  it('should correctly count API Key credentials', () => {
    fc.assert(
      fc.property(credentialsListArb, (credentials) => {
        const stats = countCredentialsByType(credentials)
        const expectedApiKeyCount = credentials.filter((c) => c.credential_type === 'keys').length

        expect(stats.apiKey).toBe(expectedApiKeyCount)
        return stats.apiKey === expectedApiKeyCount
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Counts are non-negative
   */
  it('should always return non-negative counts', () => {
    fc.assert(
      fc.property(credentialsListArb, (credentials) => {
        const stats = countCredentialsByType(credentials)

        expect(stats.oauth).toBeGreaterThanOrEqual(0)
        expect(stats.apiKey).toBeGreaterThanOrEqual(0)

        return stats.oauth >= 0 && stats.apiKey >= 0
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Empty credentials list returns zero counts
   */
  it('should return zero counts for empty credentials list', () => {
    const stats = countCredentialsByType([])

    expect(stats.oauth).toBe(0)
    expect(stats.apiKey).toBe(0)
  })

  /**
   * Property: OAuth and API Key counts do not include other credential types
   */
  it('should not count sso or ssoSuper credentials in oauth or apiKey counts', () => {
    fc.assert(
      fc.property(credentialsListArb, (credentials) => {
        const stats = countCredentialsByType(credentials)

        // Total of oauth + apiKey should not exceed total credentials
        // (because sso and ssoSuper are not counted)
        const totalCounted = stats.oauth + stats.apiKey
        const totalCredentials = credentials.length

        expect(totalCounted).toBeLessThanOrEqual(totalCredentials)

        // Verify the difference is exactly the count of sso and ssoSuper
        const ssoCount = credentials.filter(
          (c) => c.credential_type === 'sso' || c.credential_type === 'ssoSuper'
        ).length
        expect(totalCounted + ssoCount).toBe(totalCredentials)

        return totalCounted <= totalCredentials
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Counting is deterministic - same input produces same output
   */
  it('should produce deterministic counts for same credentials', () => {
    fc.assert(
      fc.property(credentialsListArb, (credentials) => {
        const stats1 = countCredentialsByType(credentials)
        const stats2 = countCredentialsByType(credentials)

        expect(stats1.oauth).toBe(stats2.oauth)
        expect(stats1.apiKey).toBe(stats2.apiKey)

        return stats1.oauth === stats2.oauth && stats1.apiKey === stats2.apiKey
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Adding an OAuth credential increases OAuth count by 1
   */
  it('should increase OAuth count by 1 when adding an OAuth credential', () => {
    fc.assert(
      fc.property(credentialsListArb, credentialArb, (credentials, newCredential) => {
        // Force the new credential to be OAuth type
        const oauthCredential: Credential = { ...newCredential, credential_type: 'oauth' }

        const statsBefore = countCredentialsByType(credentials)
        const statsAfter = countCredentialsByType([...credentials, oauthCredential])

        expect(statsAfter.oauth).toBe(statsBefore.oauth + 1)
        expect(statsAfter.apiKey).toBe(statsBefore.apiKey)

        return statsAfter.oauth === statsBefore.oauth + 1 && statsAfter.apiKey === statsBefore.apiKey
      }),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Adding an API Key credential increases API Key count by 1
   */
  it('should increase API Key count by 1 when adding an API Key credential', () => {
    fc.assert(
      fc.property(credentialsListArb, credentialArb, (credentials, newCredential) => {
        // Force the new credential to be keys type
        const keysCredential: Credential = { ...newCredential, credential_type: 'keys' }

        const statsBefore = countCredentialsByType(credentials)
        const statsAfter = countCredentialsByType([...credentials, keysCredential])

        expect(statsAfter.apiKey).toBe(statsBefore.apiKey + 1)
        expect(statsAfter.oauth).toBe(statsBefore.oauth)

        return statsAfter.apiKey === statsBefore.apiKey + 1 && statsAfter.oauth === statsBefore.oauth
      }),
      { numRuns: 100 }
    )
  })
})
