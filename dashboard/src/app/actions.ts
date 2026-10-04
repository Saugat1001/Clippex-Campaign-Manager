"use server"

import { prisma } from "@/lib/prisma"
import { revalidatePath } from "next/cache"

export async function acceptSubmission(submissionId: string) {
  try {
    await prisma.submissions.update({
      where: { id: BigInt(submissionId) },
      data: { status: 'accepted', updated_at: new Date() }
    })
    revalidatePath('/')
    revalidatePath('/clips')
    revalidatePath('/clippers')
    return { success: true }
  } catch (error) {
    console.error("Failed to accept:", error)
    return { success: false, error: "Failed to accept submission" }
  }
}

export async function rejectSubmission(submissionId: string, reason: string = "Did not meet requirements") {
  try {
    await prisma.submissions.update({
      where: { id: BigInt(submissionId) },
      data: { status: 'rejected', reject_reason: reason, updated_at: new Date() }
    })
    revalidatePath('/')
    revalidatePath('/clips')
    revalidatePath('/clippers')
    return { success: true }
  } catch (error) {
    console.error("Failed to reject:", error)
    return { success: false, error: "Failed to reject submission" }
  }
}
